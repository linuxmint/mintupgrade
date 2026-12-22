#!/usr/bin/python3
from gi.repository import Gio, GLib
import time
import os
import datetime
from common import *
from constants import *
from apt_utils import *
import gettext, locale
import traceback
import subprocess
import filecmp
import platform
from pathlib import Path

import apt
import apt_pkg
import aptsources.sourceslist
import aptkit.simpleclient

import pycurl

apt_pkg.config.set("APT::Get::Always-Include-Phased-Updates", "true")

# i18n
APP = 'mintupgrade'
LOCALE_DIR = "/usr/share/locale"
locale.bindtextdomain(APP, LOCALE_DIR)
gettext.bindtextdomain(APP, LOCALE_DIR)
gettext.textdomain(APP)
_ = gettext.gettext

ERROR_APT_DESTINATION = []
ERROR_APT_DESTINATION.append(_("The package repositories need to point towards the new release (%s/%s).") \
    % (DESTINATION_BASE_CODENAME, DESTINATION_CODENAME))
ERROR_APT_DESTINATION.append(_("This should have be done by the Upgrade Tool already."))
ERROR_APT_DESTINATION.append(_("Were the repositories modified since?"))
ERROR_APT_DESTINATION.append(_("Re-run the Upgrade tool so that it migrates the repositories again."))

# User agent used by pycurl requests
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

class bcolors:
    MAGENTA = '\033[95m' # Magenta
    BLUE = '\033[94m' # Light Blue
    GREEN = '\033[92m' # Light Green
    ORANGE = '\033[38;5;202m' # Orange
    RED = '\033[91m' # Light Red
    ENDC = '\033[0m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'

def run_command(command):
    print(f"{bcolors.ORANGE}{command}{bcolors.ENDC}", flush=True)
    try:
        subprocess.check_call("LANGUAGE=C LANG=C " + command, shell=True, start_new_session=True)
    except subprocess.CalledProcessError as e:
        print_error("Error - Return code: %s" % e.returncode)
        return False
    return True

def print_error(string):
    print_output(string, bcolors.RED)

def print_output(string, color=bcolors.MAGENTA):
    print(f"{color}{string}{bcolors.ENDC}", flush=True)

def get_desktop():
    desktop = os.getenv("XDG_CURRENT_DESKTOP")
    if desktop == None:
        return None
    return desktop.upper().replace("X-", "")

def get_removals():
    removals = list(PACKAGES_REMOVALS)
    desktop = get_desktop()
    if desktop == "CINNAMON":
        removals += PACKAGES_REMOVALS_CINNAMON
    elif desktop == "MATE":
        removals += PACKAGES_REMOVALS_MATE
    elif desktop == "XFCE":
        removals += PACKAGES_REMOVALS_XFCE
    return removals

def upgrade_cache(cache):
    cache.upgrade(True)
    kept = []
    for pkg in cache.get_changes():
        if pkg.marked_delete and pkg.name in IMPORTANT_PACKAGES:
            kept.append(pkg.name)
    if len(kept) > 0:
        cache.clear()
        resolver = apt_pkg.ProblemResolver(cache._depcache)
        for name in kept:
            resolver.protect(cache[name]._pkg)
            cache._depcache.mark_install(cache[name]._pkg, False)
        for name in kept:
            cache._depcache.mark_install(cache[name]._pkg, True)
        try:
            cache.upgrade(True)
        except SystemError:
            cache.clear()
            cache.upgrade(True)
            return []
    return kept

class TableList():
    def __init__(self, columns):
        self.columns = columns
        self.values = []
        self.show_column_names = True

class Check():
    def __init__(self, title, description, callback=None):
        self.title = title
        self.description = description
        self.callback = callback
        self.allow_recheck = True
        self.result = RESULT_SUCCESS
        self.clean()

    def clean(self):
        # clean check state
        self.result = RESULT_SUCCESS
        self.message = ""
        self.finished = False
        self.fix = None
        self.info = []

    @async_function
    def run(self):
        print_output("\nRunning check '%s'" % self.title, bcolors.BLUE)
        self.clean()
        try:
            self.do_run()
        except Exception as e:
            self.message = traceback.format_exc()
            self.result = RESULT_EXCEPTION
        self.finalize()

    def do_run(self):
        pass

    @async_function
    def run_fix(self):
        if self.fix != None:
            print_output("\nFixing check '%s'" % self.title, bcolors.BLUE)
            try:
                self.fix()
                self.clean()
                self.do_run()
            except Exception as e:
                self.message = traceback.format_exc()
                self.result = RESULT_EXCEPTION
            self.finalize()

    def finalize(self):
        self.finished = True
        if self.callback != None:
            self.callback(self)

    def get_setting(self, key):
        return Gio.Settings(schema_id="com.linuxmint.mintupgrade").get_boolean(key)

# Info just shows an info page
class ShowInfoCheck(Check):

    def __init__(self, title, text, callback=None):
        super().__init__(title, "", callback)
        self.text = text
        self.allow_recheck = False

    def do_run(self):
        self.result = RESULT_INFO
        self.message = self.text
        print("=================")
        print("APT Repositories:")
        print("=================")
        subprocess.call("inxi -r", shell=True)
        print("=================")

# Check that the OS release/version is upgradable
class VersionCheck(Check):

    def __init__(self, callback=None):
        super().__init__(_("Linux Mint version"), _("Checking your version of Linux Mint..."), callback)
        self.allow_recheck = False

    def do_run(self):
        if self.get_setting("check-version"):
            # Check the Mint info file
            if not os.path.exists("/etc/linuxmint/info"):
                self.result = RESULT_ERROR
                self.message = _("Your version of Linux Mint is unknown. /etc/linuxmint/info is missing.")
                return

            # Check the codename/edition
            codename = None
            edition = None
            with open("/etc/linuxmint/info", "r") as info:
                for line in info:
                    line = line.strip()
                    if "EDITION=" in line:
                        edition = line.split('=')[1].replace('"', '').split()[0]
                    if "CODENAME=" in line:
                        codename = line.split('=')[1].replace('"', '').split()[0]

            if codename == DESTINATION_CODENAME and os.path.exists(UPGRADE_DONE):
                self.result = RESULT_ERROR
                self.message = _("The upgrade was successful.")
                self.allow_recheck = False
                return

            # Check codename
            if codename != ORIGIN_CODENAME and not (codename == DESTINATION_CODENAME and os.path.exists(UPGRADE_STARTED)):
                self.result = RESULT_ERROR
                self.message = _("Your version of Linux Mint is '%s'. Only %s can be upgraded to %s.") % (codename.capitalize(), ORIGIN, DESTINATION)
                return

            # Check edition
            if edition.lower() not in SUPPORTED_EDITIONS:
                self.result = RESULT_ERROR
                self.message = _("Your edition of Linux Mint is '%s'. It cannot be upgraded to %s.") % (edition, DESTINATION)
                return

            # Check architecture
            if platform.machine() != "x86_64":
                self.result = RESULT_ERROR
                self.message = _("Your architecture of Linux Mint is '%s'. It cannot be upgraded.") % platform.machine()
                return

# Check that the computer is plugged in to AC Power
class PowerCheck(Check):

    def __init__(self, callback=None):
        super().__init__(_("Power source"), _("Checking the power source..."), callback)

    def do_run(self):
        if subprocess.getoutput("hostnamectl chassis") in ["desktop", "server", "vm", "container"]:
            return
        if "off-line" in subprocess.getoutput("acpi -a"):
            self.result = RESULT_ERROR
            self.message = _("Connect the computer to a power source before attempting to upgrade.")

# Check that the computer has a recent Timeshift snapshot
class TimeshiftCheck(Check):

    def __init__(self, callback=None):
        super().__init__(_("System snapshots"), _("Checking system snapshots..."), callback)

    def do_run(self):
        if self.get_setting("check-timeshift"):
            self.result = RESULT_WARNING
            self.message = _("If the upgrade isn't successful, a system snapshot will allow you to go back in time and revert all the changes.")

            if os.path.exists("/usr/bin/timeshift"):
                today = datetime.datetime.today().strftime('%Y-%m-%d')
                if today in subprocess.getoutput("timeshift --list"):
                    self.result = RESULT_SUCCESS
                else:
                    self.fix = self.run_timeshift
                    self.info.append(_("Press 'Fix' to perform a system snapshot."))

    def run_timeshift(self):
        subprocess.getoutput("timeshift-gtk")

# Check the APT cache
class APTCacheCheck(Check):

    def __init__(self, window, callback=None):
        super().__init__(_("APT cache"), _("Checking the APT cache..."), callback)
        self.cache_updated = False
        self.pkgs_to_remove = []
        self.pkgs_to_install = []
        self.window = window

    def do_run(self):
        # Update the cache
        if not self.cache_updated:
            run_command("rm -rf /var/lib/apt/lists/*")
            run_command("DEBIAN_PRIORITY=critical apt-get update")
            # detect cache errors using python-apt (apt-get doesn't return proper error codes)
            try:
                cache = apt.Cache()
                cache.open()
                cache.update()
            except:
                self.result = RESULT_ERROR
                self.message = _("Your package cache can't refresh correctly. Run 'apt update' and fix the errors it displays.")
                return
            self.cache_updated = True

        cache = apt.Cache()

        # Check broken packages
        if cache.broken_count > 0:
            self.result = RESULT_ERROR
            self.message = _("Some of your packages are broken. Run 'apt install -f' to fix the issue.")
            return

        if not apt_points_to_destination():
            # Check updates
            if self.get_setting("check-updates"):
                for pkg in CHECK_UP_TO_DATE:
                    if pkg in cache:
                        pkg = cache[pkg]
                        if pkg.is_installed and pkg.installed.version != pkg.candidate.version:
                            self.result = RESULT_ERROR
                            self.message = _("Your operating system is not up to date. Apply available updates before attempting the upgrade.")
                            return

            # Check pkgs to remove
            self.pkgs_to_remove = []
            for pkg_name in CHECK_ABSENT:
                if pkg_name in cache.keys():
                    pkg = cache[pkg_name]
                    if pkg.is_installed:
                        self.pkgs_to_remove.append(pkg.name)

            # Check pkgs to install
            self.pkgs_to_install = []
            for pkg_name in CHECK_PRESENT:
                if pkg_name in cache.keys():
                    pkg = cache[pkg_name]
                    if not pkg.is_installed:
                        self.pkgs_to_install.append(pkg.name)

            if len(self.pkgs_to_remove) > 0 or len(self.pkgs_to_install) > 0:
                self.result = RESULT_WARNING
                self.message = _("The following operations need to be performed:")

                table_list = TableList([_("Package"), _("Operation")])
                for pkg in self.pkgs_to_install:
                    table_list.values.append([pkg, _("needs to be installed")])
                for pkg in self.pkgs_to_remove:
                    table_list.values.append([pkg, _("needs to be removed")])

                self.info.append(table_list)
                self.fix = self.install_remove_pkgs
                return

    def install_remove_pkgs(self):
        apt = aptkit.simpleclient.SimpleAPTClient(self.window)
        apt.set_finished_callback(self.on_transaction_finished)
        apt.set_cancelled_callback(self.on_transaction_finished)
        if len(self.pkgs_to_remove) > 0:
            self.busy = True
            apt.remove_packages(self.pkgs_to_remove)
            while self.busy:
                time.sleep(0.2)
        if len(self.pkgs_to_install) > 0:
            self.busy = True
            apt.install_packages(self.pkgs_to_install)
            while self.busy:
                time.sleep(0.2)

    def on_transaction_finished(self, transaction=None, exit_state=None):
        self.busy = False


# Check that the APT repos are OK
class APTRepoCheck(Check):

    def __init__(self, callback=None):
        super().__init__(_("Package repositories"), _("Checking package repositories..."), callback)

    def do_run(self):

        apt_pkg.init_config()
        self.sources = aptsources.sourceslist.SourcesList(withMatcher=False, deb822=True)
        self.mint_repos = []
        self.base_repos = []
        self.foreign_repos = []
        for source in self.sources:
            if source.disabled:
                # commented out repos
                continue
            if not source.uri:
                # repos file entries themselves
                continue
            if source.dist == "stable":
                # 3rd party repository which target Debian stable
                continue
            if ORIGIN_CODENAME in source.dist or DESTINATION_CODENAME in source.dist:
                self.mint_repos.append(source)
            elif ORIGIN_BASE_CODENAME in source.dist or DESTINATION_BASE_CODENAME in source.dist:
                self.base_repos.append(source)
            else:
                self.foreign_repos.append(source)

        # Foreign repositories which codename is not in the origin or the destination (mint or base)
        if len(self.foreign_repos) > 0:
            self.result = RESULT_ERROR
            self.message = _("The following repositories do not explicitly support your version of Linux Mint.")
            self.fix = self.disable_foreign_repos
            table_list = TableList([""])
            table_list.show_column_names = False
            for repo in self.foreign_repos:
                repo_string = f"{repo.uri} {repo.dist} " + " ".join(repo.comps)
                table_list.values.append([repo_string])
            self.info.append(table_list)
            self.info.append(_("These repositories need to be disabled."))
            return

        # Check policy
        mint_layer_found = False
        output = subprocess.getoutput('apt-cache policy')
        for line in output.split("\n"):
            line = line.strip()
            if line.startswith("700") and line.endswith("Packages") and "/upstream" in line:
                mint_layer_found = True
                break
        if not mint_layer_found:
            self.result = RESULT_ERROR
            self.message = _("Your APT policy is incorrect.")
            self.info.append(_("Reboot your computer."))
            self.allow_recheck = False
            return

        # Check up-to-date-ness on Mint mirror
        problems = []
        reachable, mint_timestamp = self.query_url("http://packages.linuxmint.com/db/version")
        if mint_timestamp is None:
            problems.append(_("%s is unreachable") % "http://packages.linuxmint.com")
        else:
            mint_date = datetime.datetime.fromtimestamp(mint_timestamp)
            now = datetime.datetime.now()
            mint_age = (now - mint_date).days
            print_output(f"Mint repository last modified on {mint_date}")

            for repo in self.mint_repos:
                if "packages.linuxmint.com" in repo.uri:
                    continue
                reachable, timestamp = self.query_url("%s/db/version" % repo.uri)
                if timestamp == None:
                    # Retry with standard repo layout (for repos which use the mint codenames)
                    for suite in repo.dist.split():
                        new_dist = suite.replace(ORIGIN_CODENAME, DESTINATION_CODENAME)
                        url = "%s/dists/%s/Release" % (repo.uri, new_dist)
                        reachable, timestamp = self.query_url(url)
                        if timestamp == None:
                            break
                if timestamp == None:
                    problems.append(_("%s is unreachable") % repo.uri)
                elif mint_age > 2:
                    date = datetime.datetime.fromtimestamp(timestamp)
                    offset = (mint_date - date).days
                    if mint_age > 2 and offset > 2:
                        problems.append(_("%s is not up to date. Switch to a different mirror.") % repo.uri)

        # Check the base repos can handle destination codename
        for repo in self.base_repos:
            for suite in repo.dist.split():
                new_dist = suite.replace(ORIGIN_BASE_CODENAME, DESTINATION_BASE_CODENAME)
                url = "%s/dists/%s/Release" % (repo.uri, new_dist)
                reachable, timestamp = self.query_url(url)
                if not reachable:
                    problems.append(_("%s does not support %s") % (repo.uri, new_dist))

        if len(problems) > 0:
            self.result = RESULT_ERROR
            self.message = _("The following problems were found:")
            table_list = TableList([""])
            table_list.show_column_names = False
            for problem in problems:
                table_list.values.append([problem])
            self.info.append(table_list)
            self.fix = self.run_mintsources
            return

    def query_url(self, url):
        try:
            if (url.startswith(APT_CACHER_NG_HTTPS)):
                url = 'https://' + url[len(APT_CACHER_NG_HTTPS):]

            c = pycurl.Curl()
            c.setopt(pycurl.URL, url)
            c.setopt(pycurl.CONNECTTIMEOUT, 30)
            c.setopt(pycurl.TIMEOUT, 30)
            c.setopt(pycurl.FOLLOWLOCATION, 1)
            c.setopt(pycurl.NOBODY, 1)
            c.setopt(pycurl.OPT_FILETIME, 1)
            c.setopt(pycurl.USERAGENT, USER_AGENT)
            c.perform()
            code = c.getinfo(pycurl.RESPONSE_CODE)
            filetime = c.getinfo(pycurl.INFO_FILETIME)
        except Exception as e:
            return (False, None)
        if code >= 400:
            return (False, None)
        if filetime < 0:
            return (True, None)
        return (True, filetime)

    def disable_foreign_repos(self):
        for repo in self.foreign_repos:
            repo.set_enabled(False)
        self.sources.save()

    def run_mintsources(self):
        subprocess.getoutput("mintsources")

# Check APT held packages
class APTHeldCheck(Check):

    def __init__(self, callback=None):
        super().__init__(_("Held packages"), _("Looking for held packages..."), callback)

    def do_run(self):
        self.held = get_held_packages()
        if len(self.held) > 0:
            self.result = RESULT_ERROR
            self.message = _("The following packages are held:")
            self.fix = self.unhold_packages
            table_list = TableList([""])
            table_list.show_column_names = False
            for pkg in self.held:
                table_list.values.append([pkg.name])
            self.info.append(table_list)
            self.info.append(_("Held packages can break the upgrade."))
            return

    def unhold_packages(self):
        if len(self.held) > 0:
            pkgs = []
            for pkg in self.held:
                pkgs.append(pkg.name)
            run_command('apt-mark unhold %s' % " ".join(pkgs))

# Check APT foreign packages
class APTForeignCheck(Check):

    def __init__(self, callback=None):
        super().__init__(_("Foreign packages"), _("Looking for foreign packages..."), callback)

    def do_run(self):
        orphans, orphan_t64_names, foreigns = get_foreign_packages(find_orphans=False, find_downgradable_packages=True)
        removals = get_removals()
        self.foreigns = [foreign for foreign in foreigns if foreign[0].shortname not in removals]
        if len(self.foreigns) > 0:
            self.result = RESULT_ERROR
            self.message = _("The following packages need to be downgraded back to official versions:")
            self.fix = self.downgrade_foreign_packages
            table_list = TableList([_("Package"), _("Installed Version"), _("Official version"), _("Archive")])
            for foreign in self.foreigns:
                installed_pkg, version, official_pkg, archive = foreign
                table_list.values.append([installed_pkg.name, version, official_pkg.version, archive])
            self.info.append(table_list)
            self.info.append(_("Otherwise these packages can create conflicts."))
            return

    def downgrade_foreign_packages(self):
        if len(self.foreigns) > 0:
            official_versions = {}
            for foreign in self.foreigns:
                installed_pkg, version, official_pkg, archive = foreign
                official_versions[installed_pkg.name] = official_pkg
            conflicting = []
            for official_pkg in official_versions.values():
                if official_pkg.package.name in conflicting:
                    continue
                for dependency in official_pkg.get_dependencies("Conflicts", "Breaks"):
                    for target in dependency.target_versions:
                        name = target.package.name
                        if target.package.shortname == official_pkg.package.shortname:
                            continue
                        if name in official_versions and official_versions[name].version == target.version:
                            conflicting.append(name)
            pkgs = []
            for name, official_pkg in official_versions.items():
                if name in conflicting:
                    print_output(f"Not downgrading {name}, it conflicts with other official versions and will be removed")
                    continue
                pkgs.append("%s=%s" % (name, official_pkg.version))
            run_command('%s install --allow-downgrades %s %s' % (APT_GET, APT_QUIET, " ".join(pkgs)))

class APTMultiarchCheck(Check):

    def __init__(self, callback=None):
        super().__init__(_("Foreign packages"), _("Looking for foreign packages..."), callback)
        # The following msgids will be used later on, when translated.
        msgid = _("32-bit packages")
        msgid = _("Looking for 32-bit packages...")

    def do_run(self):
        cache = apt.Cache()
        native_arch = apt_pkg.get_architectures()[0]
        blocking = []
        for pkg in cache:
            if not pkg.is_installed or pkg.architecture() == native_arch:
                continue
            if pkg.shortname not in cache:
                continue
            native_pkg = cache[pkg.shortname]
            if not native_pkg.is_installed or pkg.candidate is None or native_pkg.candidate is None:
                continue
            if pkg.candidate.record.get("Multi-Arch") == "same" and pkg.candidate.version != native_pkg.candidate.version:
                blocking.append(pkg.name)
        if len(blocking) > 0:
            self.removals = []
            output = subprocess.getoutput("%s --simulate remove %s" % (APT_GET, " ".join(blocking)))
            for line in output.split("\n"):
                if line.startswith("Remv "):
                    self.removals.append(line.split()[1])
            if len(self.removals) == 0:
                self.removals = blocking
            self.result = RESULT_ERROR
            self.message = _("The following operations need to be performed:")
            table_list = TableList([_("Package"), _("Operation")])
            for name in self.removals:
                table_list.values.append([name, _("needs to be removed")])
            self.info.append(table_list)
            self.info.append(_("Otherwise these packages can create conflicts."))
            self.fix = self.remove_packages

    def remove_packages(self):
        run_command("%s remove --yes %s" % (APT_GET, " ".join(self.removals)))

# Check APT orphan packages
class APTOrphanCheck(Check):

    def __init__(self, pre_upgrade_orphans, callback):
        # return the list found to the pre_upgrade_orphans argument
        super().__init__(_("Orphan packages"), _("Looking for orphan packages..."), callback)
        self.pre_upgrade_orphans = pre_upgrade_orphans

    def do_run(self):
        self.pre_upgrade_orphans.clear()

        orphans, orphan_t64_names, foreigns = get_foreign_packages(find_orphans=True, find_downgradable_packages=False)
        if len(orphans) > 0:
            for orphan in orphans:
                pkg, version = orphan
                if pkg.name.startswith("linux-image-"):
                    continue
                if pkg.name.startswith("linux-headers-"):
                    continue
                self.pre_upgrade_orphans.append(pkg.name)

        self.info = []

        if len(self.pre_upgrade_orphans) > 0:
            self.result = RESULT_INFO
            self.info = []
            self.allow_recheck = True
            self.message = _("The following packages do not exist in the repositories:")
            table_list = TableList([""])
            table_list.show_column_names = False
            for orphan in self.pre_upgrade_orphans:
                table_list.values.append([orphan])
            self.info.append(table_list)
            self.info.append(_("In some rare cases orphan packages can interfere with the upgrade."))
            self.info.append(_("If you decide to uninstall some of these packages press 'Check again' after their removal."))
            self.info.append(_("Press 'OK' to continue with the upgrade."))
            return

        self.result = RESULT_SUCCESS

# Remove newly orphaned pkgs (post upgrade)
class APTRemoveOrphansCheck(Check):

    def __init__(self, pre_upgrade_orphans, callback):
        # orphans is the list of orphan pkgs pre-upgrade
        super().__init__(_("Orphan packages"), _("Removing newly orphaned packages..."), callback)
        self.pre_upgrade_orphans = pre_upgrade_orphans

    def do_run(self):
        orphan_pkgs = []
        orphans, orphan_t64_names, foreigns = get_foreign_packages(find_orphans=True, find_downgradable_packages=False)
        if len(orphans) > 0:
            for orphan in orphans:
                pkg, version = orphan
                if pkg.name.startswith("linux-image-"):
                    continue
                if pkg.name.startswith("linux-headers-"):
                    continue
                if pkg.name in NEW_ORPHANS_TO_KEEP:
                    continue
                if pkg.name in self.pre_upgrade_orphans:
                    print(f"Orphan {pkg.name} was already an orphan pre-upgrade, skipping it.")
                    continue
                if pkg.name.startswith("postgresql-") and os.path.exists("/var/lib/postgresql/%s" % pkg.name[len("postgresql-"):]):
                    print(f"Orphan {pkg.name} still has PostgreSQL data, skipping it.")
                    continue
                print(f"New orphan detected: {pkg.name}")
                orphan_pkgs.append(pkg.name)

        if len(orphan_pkgs) > 0:
            # Remove newly orphaned packages
            print_output("Removing newly orphaned packages")
            for removal in orphan_pkgs:
                if not is_known_by_dpkg(removal):
                    continue
                output = subprocess.getoutput("LANGUAGE=C LANG=C %s --simulate purge %s" % (APT_GET, removal))
                others = []
                for line in output.split("\n"):
                    if line.startswith("Purg ") and line.split()[1] not in orphan_pkgs:
                        others.append(line.split()[1])
                if len(others) > 0:
                    print(f"Keeping {removal}, removing it would also remove: {' '.join(others)}")
                    continue
                run_command('%s purge --yes %s' % (APT_GET, removal))

        if len(orphan_t64_names) > 0:
            # Upgrade t64 orphans to t64 versions
            print_output("Migrating t64 orphans")
            for name in orphan_t64_names:
                # The return code indicates a failure if some packages were not found, so ignore it.
                run_command('%s install %s %s' % (APT_GET, APT_QUIET, name))

# Switch to the target repositories
class UpdateReposCheck(Check):

    def __init__(self, callback=None):
        super().__init__(_("Package repositories"), _("Pointing to the new release..."), callback)

    def do_run(self):
        Path("/var/lib/linuxmint").mkdir(parents=True, exist_ok=True)
        Path(UPGRADE_STARTED).touch()
        if not apt_points_to_destination():
            for backup in [BACKUP_FSTAB, BACKUP_LOCALEDEF]:
                if os.path.exists(backup):
                    print_output(f"Removing {backup}, left by a previous upgrade attempt")
                    os.unlink(backup)
        apt_pkg.init_config()
        self.sources = aptsources.sourceslist.SourcesList(withMatcher=False, deb822=True)
        for source in self.sources:
            if not source.uri:
                # repos file entries themselves
                continue
            old_dist = source.dist
            if DESTINATION_CODENAME in source.dist or DESTINATION_BASE_CODENAME in source.dist:
                # already points to target
                print_output("%s already points to %s" % (source.uri, source.dist))
            elif ORIGIN_CODENAME in source.dist:
                # Mint repo
                source.dist = source.dist.replace(ORIGIN_CODENAME, DESTINATION_CODENAME)
                print_output("Switching %s to %s" % (source.uri, source.dist))
            elif ORIGIN_BASE_CODENAME in source.dist:
                # Base repo
                source.dist = source.dist.replace(ORIGIN_BASE_CODENAME, DESTINATION_BASE_CODENAME)
                print_output(f"Switching {source.uri} to {source.dist}")
            if source.dist != old_dist and isinstance(source, aptsources.sourceslist.SourceEntry) and source.invalid:
                # python-apt flags lines with options it doesn't support (signed-by...) as invalid,
                # and saves them unmodified, ignoring the new dist. So we replace the suite in the line
                # ourselves, after the URI, so the keyring path (often named after the codename) isn't touched.
                position = source.line.find(source.uri) + len(source.uri)
                source.line = source.line[:position] + source.line[position:].replace(old_dist, source.dist, 1)
        self.sources.save()

        # Convert official souces to DEB822 format
        sources_dir = "/etc/apt/sources.list.d/"
        for name in ["official-package-repositories", "official-source-repositories", "official-dbgsym-repositories"]:
            list_path = f"{sources_dir}{name}.list"
            if not os.path.exists(list_path):
                continue
            print_output(f"Converting {name}.list to the DEB822 format")
            stanzas = []
            for source in self.sources:
                if source.file != list_path or not source.uri:
                    continue
                components = " ".join(source.comps)
                stanza = f"Types: {source.type}\nURIs: {source.uri}\nSuites: {source.dist}\nComponents: {components}\n"
                if name == "official-dbgsym-repositories":
                    keyring = KEYRING_DBGSYM
                elif source.dist == DESTINATION_CODENAME:
                    keyring = KEYRING_MINT
                else:
                    keyring = KEYRING_BASE
                if keyring is not None and not source.disabled and os.path.exists(keyring):
                    stanza += f"Signed-By: {keyring}\n"
                if source.disabled:
                    stanza += "Enabled: no\n"
                stanzas.append(stanza)
            with open(f"{sources_dir}{name}.sources", "w") as sources_file:
                sources_file.write("# Do not edit this file manually, use Software Sources instead.\n\n")
                sources_file.write("\n".join(stanzas))
            os.remove(list_path)

# Check conflicts and HDD space
class SimulateUpgradeCheck(Check):

    def __init__(self, callback=None):
        super().__init__(_("Upgrade simulation"), _("Simulating upgrade to check hard disk space and potential issues..."), callback)

    def do_run(self):
        if not apt_points_to_destination():
            self.result = RESULT_ERROR
            self.allow_recheck = False
            for line in ERROR_APT_DESTINATION:
                self.info.append(line)
            return

        cache = apt.Cache()
        try:
            upgrade_cache(cache)
        except SystemError:
            self.result = RESULT_ERROR
            self.info.append(_("The simulation was not successful."))
            table_list = TableList([""])
            table_list.show_column_names = False
            output = subprocess.getoutput("%s --simulate dist-upgrade" % APT_GET)
            for line in output.split("\n"):
                if line.startswith(" ") or line.startswith("E:"):
                    table_list.values.append([line.rstrip()])
            self.info.append(table_list)
            self.info.append(_("Use apt-get in a terminal to troubleshoot and solve the issue."))
            return
        changes = cache.get_changes()
        incorrect_removals = []
        kept_packages = []
        new_packages = []
        removed_packages = []
        unwanted_removals = []
        for pkg in changes:
            if pkg.is_installed:
                if pkg.marked_delete:
                    if pkg.name in IMPORTANT_PACKAGES:
                        unwanted_removals.append(pkg.name)
                    else:
                        removed_packages.append(pkg.name)
            elif pkg.marked_install:
                new_packages.append(pkg.name)

        if cache.keep_count > 0:
            # kept packages are not part of the changes...
            upgradable_cache_packages = [pkg.name for pkg in cache if pkg.is_upgradable]
            upgradable_changes_packages = [pkg.name for pkg in changes if pkg.is_upgradable]
            kept_packages = list(set(upgradable_cache_packages).difference(set(upgradable_changes_packages)))

        num_new = len(new_packages)
        num_updated = cache.install_count - num_new

        if len(unwanted_removals) > 0:
            self.result = RESULT_ERROR
            self.info.append(_("The simulation was not successful."))
            self.info.append(_("Upgrading would remove the following important packages:"))
            table_list = TableList([_("Unwanted removals")])
            for pkg in unwanted_removals:
                table_list.values.append([pkg])
            self.info.append(table_list)
            self.info.append(_("This is a sign that something is wrong and needs to be fixed before going further."))
            self.info.append("---")
            self.info.append("<b>%s</b>" % _("Recommended solution"))
            self.info.append(_("Use apt-get in a terminal to troubleshoot and solve the issue."))
            self.info.append(_("Don't hesitate to seek help on the forums and the chat room."))
            self.info.append("---")
            self.info.append("<b>%s</b>" % _("Additional information"))
            self.info.append(_("The information below might help solve the issue."))
            self.show_list(_("Kept packages"), kept_packages)
            self.show_list(_("Removed packages"), removed_packages)
            self.show_list(_("Added packages"), new_packages)
            self.info.append(_("Packages updated: %d, added: %d , kept: %d, deleted: %d") % (num_updated, num_new, len(kept_packages), len(removed_packages)))
            return

        self.info.append(_("Upgrading will perform the following changes."))

        self.check_disk_space_requirements(cache)
        if self.result != RESULT_ERROR:
            self.result = RESULT_INFO
            self.info.append(_("Packages updated: %d, added: %d , kept: %d, deleted: %d") % (num_updated, num_new, len(kept_packages), len(removed_packages)))
            self.show_list(_("Kept packages"), kept_packages)
            if len(kept_packages) > 0:
                self.info.append(_("Note: Ideally, no packages should be kept. This might indicate an issue."))
            self.show_list(_("Added packages"), new_packages)
            self.show_list(_("Removed packages"), removed_packages)
            if len(removed_packages) > 0:
                self.info.append(_("Go through the list above and make sure you are happy with the removals before going further with the upgrade."))

    def show_list(self, col_name, l):
        if len(l) > 0:
            table_list = TableList([col_name])
            for i in l:
                table_list.values.append([i])
            self.info.append(table_list)

    def check_disk_space_requirements(self, cache):
        download_size = 0.0
        additional_space_needed = 0.0

        # get download size
        pm = apt_pkg.PackageManager(cache._depcache)
        fetcher = apt_pkg.Acquire()

        # this may fail, but you'll still get the download size, vs cache.required_download
        try:
            pm.get_archives(fetcher, cache._list, cache._records)
        except:
            pass

        download_size = fetcher.fetch_needed
        # additional space needed when all finished
        additional_space_needed = cache._depcache.usr_size
        if additional_space_needed < 0:
            additional_space_needed = 0.0

        # gather mount info so we calculate free space correctly.
        mounted = []
        mnt_map = {}
        fs_free = {}
        with open("/proc/mounts", errors="replace") as mounts:
            for line in mounts:
                try:
                    (what, where, fs, options, a, b) = line.split()
                except ValueError as e:
                    continue
                if not where in mounted:
                    mounted.append(where)
        # make sure mounted is sorted by longest path
        mounted.sort(key=len, reverse=True)

        class FreeSpace(object):
            " helper class that represents the free space on each mounted fs "
            def __init__(self, initialFree):
                self.initial_free = initialFree
                self.free = initialFree
                self.need = 0

        def make_fs_id(d):
            """ return 'id' of a directory so that directories on the
                same filesystem get the same id (simply the mount_point)
            """
            for mount_point in mounted:
                if d.startswith(mount_point):
                    return mount_point
            return "/"

        archivedir = apt_pkg.config.find_dir("Dir::Cache::archives")

        for d in ["/", "/usr", "/boot", archivedir, "/tmp/"]:
            d = os.path.realpath(d)
            fs_id = make_fs_id(d)
            if os.path.exists(d):
                st = os.statvfs(d)
                free = st.f_bavail * st.f_frsize
            else:
                free = 0
            if fs_id in mnt_map:
                fs_free[d] = fs_free[mnt_map[fs_id]]
            else:
                mnt_map[fs_id] = d
                fs_free[d] = FreeSpace(free)

        kernel_size = 16 * 1024 * 1024
        initrd_size = 175 * 1024 * 1024
        kernel_path = "/boot/vmlinuz-%s" % platform.release()
        initrd_path = "/boot/initrd.img-%s" % platform.release()
        if os.path.exists(kernel_path):
            kernel_size = os.path.getsize(kernel_path)
        if os.path.exists(initrd_path):
            initrd_size = os.path.getsize(initrd_path)

        # sum up space requirements
        for (dir, size) in [
            (archivedir, download_size),
            ("/usr", additional_space_needed),
            # plus 50M safety buffer in /usr
            ("/usr", 50 * 1024 * 1024), # buffer
            ("/boot", kernel_size + 2 * initrd_size),
            ("/tmp", 5 * 1024 * 1024),   # /tmp for dkms LP: #427035
            ("/", 500 * 1024 * 1024),
        ]:
            # we are ensuring we have more than enough free space not less
            if size < 0:
                continue
            dir = os.path.realpath(dir)
            fs_free[dir].free -= size
            fs_free[dir].need += size

        for dir in fs_free:
            free_needed_str = GLib.format_size(fs_free[dir].need)
            initial_free_str = GLib.format_size(fs_free[dir].initial_free)
            if fs_free[dir].free < 0:
                free_at_least_str = GLib.format_size(abs(fs_free[dir].free) + 1024 * 1024 * 10)
                self.result = RESULT_ERROR
                self.info.append(_("You need %s on '%s' but only have %s. You must free an additional %s.") \
                    % (free_needed_str, make_fs_id(dir), initial_free_str, free_at_least_str))
                return

        self.info.append(_("Download size: %s. Additional space needed: %s.") % (GLib.format_size(download_size), GLib.format_size(additional_space_needed)))

# Download updates
class DownloadCheck(Check):

    def __init__(self, window, callback=None):
        super().__init__(_("Package download"), _("Downloading packages..."), callback)
        self.window = window

    def do_run(self):
        if not apt_points_to_destination():
            self.result = RESULT_ERROR
            self.allow_recheck = False
            for line in ERROR_APT_DESTINATION:
                self.info.append(line)
            return
        ret = run_command("%s dist-upgrade --download-only --yes" % APT_GET)
        if not ret:
            self.message = _("An error occurred while downloading the packages.")
            self.result = RESULT_ERROR

# Inhibit session
class InhibitCheck(Check):

    def __init__(self, callback=None):
        super().__init__(_("Session inhibition"), _("Inhibiting session..."), callback)

    def do_run(self):
        cmd = ["mintupgrade-inhibit-power", os.getenv("SUDO_UID")]
        subprocess.Popen(cmd)

class PreUpgradeCheck(Check):

    def __init__(self, callback=None):
        super().__init__(_("Upgrade preparation"), _("Preparing the upgrade..."), callback)

    def do_run(self):
        if not apt_points_to_destination():
            self.result = RESULT_ERROR
            self.allow_recheck = False
            for line in ERROR_APT_DESTINATION:
                self.info.append(line)
            return

        if not os.path.exists(BACKUP_FSTAB):
            print_output("Saving /etc/fstab")
            os.system("cp /etc/fstab %s" % BACKUP_FSTAB)

        if IS_LMDE and not os.path.exists(BACKUP_LOCALEDEF):
            print_output("Saving locales definition")
            os.system("localedef --list-archive > %s" % BACKUP_LOCALEDEF)

        print_output("Removing blacklisted packages")
        for removal in PACKAGES_PRE_REMOVALS:
            if is_known_by_dpkg(removal):
                run_command('%s remove --yes %s' % (APT_GET, removal))

        # Disable mintsystem during the upgrade
        os.system("crudini --set /etc/linuxmint/mintSystem.conf global enabled False")

class DistUpgradeCheck(Check):

    def __init__(self, callback=None):
        super().__init__(_("Upgrade phase"), _("Upgrading the system..."), callback)

    def do_run(self):

        if not apt_points_to_destination():
            self.result = RESULT_ERROR
            self.allow_recheck = False
            for line in ERROR_APT_DESTINATION:
                self.info.append(line)
            return

        fallback_commands = []
        fallback_commands.append("dpkg --force-confold --configure -a")
        fallback_commands.append("%s install %s" % (APT_GET, APT_QUIET))
        try:
            kept = upgrade_cache(apt.Cache())
        except SystemError:
            kept = []
        if not self.try_command(5, '%s dist-upgrade %s %s' % (APT_GET, APT_QUIET, " ".join(kept)), fallback_commands):
            self.result = RESULT_ERROR
            self.message = _("An issue was detected during the upgrade.")
            self.info.append(self.get_status())
            return

    def try_command(self, num_times, command, fallback_commands):
        for i in range(num_times):
            ret = run_command(command)
            if ret == True:
                return True
            print_error("Error detected on try #%d..." % (i+1))
            if (i+1) < num_times:
                print_output("Retrying...")
            for fallback_command in fallback_commands:
                run_command(fallback_command)
        return False

    def get_status(self):
        cache = apt.Cache()
        cache.upgrade(True)
        message = _("%d packages still need to be updated (%d kept, %d deleted)") % (cache.install_count, cache.keep_count, cache.delete_count)
        return message

class PostUpgradeCheck(Check):

    def __init__(self, callback=None):
        super().__init__(_("Final phase"), _("Finalizing the upgrade..."), callback)

    def do_run(self):

        if not apt_points_to_destination():
            self.result = RESULT_ERROR
            self.allow_recheck = False
            for line in ERROR_APT_DESTINATION:
                self.info.append(line)
            return

        edition = subprocess.getoutput("crudini --get /etc/linuxmint/info DEFAULT EDITION")
        edition = edition.lower().replace('"', '')
        mint_meta = "mint-meta-%s" % edition

        # Install meta-package
        print_output("Re-installing the meta-package")
        if not run_command('%s install %s --no-install-recommends %s' % (APT_GET, APT_QUIET, mint_meta)):
            self.result = RESULT_ERROR
            self.message = _("%s could not be installed.") % mint_meta
            return

        # Install codecs
        print_output("Re-installing the multimedia codecs")
        if not run_command('%s install %s --no-install-recommends mint-meta-codecs' % (APT_GET, APT_QUIET)):
            self.result = RESULT_ERROR
            self.message = _("mint-meta-codecs could not be installed.")
            return

        desktop = get_desktop()

        # Install new packages
        print_output("Installing new packages")
        additions = list(PACKAGES_ADDITIONS)
        if desktop == "CINNAMON":
            print_output("Installing new packages for Cinnamon as well")
            additions += PACKAGES_ADDITIONS_CINNAMON
        elif desktop == "MATE":
            print_output("Installing new packages for MATE as well")
            additions += PACKAGES_ADDITIONS_MATE
        elif desktop == "XFCE":
            print_output("Installing new packages for Xfce as well")
            additions += PACKAGES_ADDITIONS_XFCE
        if len(additions) > 0:
            if not run_command('%s install %s --no-install-recommends %s' % (APT_GET, APT_QUIET, " ".join(additions))):
                self.result = RESULT_ERROR
                self.message = _("The following packages could not be installed:")
                table_list = TableList([""])
                table_list.show_column_names = False
                cache = apt.Cache()
                for name in additions:
                    if name in cache:
                        pkg = cache[name]
                        if not pkg.is_installed:
                            table_list.values.append([name])
                    else:
                        table_list.values.append([name])
                self.info.append(table_list)
                return

        # Install kernel meta
        print_output("Installing kernel meta")
        if len(KERNEL_META) > 0:
            if not run_command('%s install %s --no-install-recommends %s' % (APT_GET, APT_QUIET, " ".join(KERNEL_META))):
                self.result = RESULT_ERROR
                self.message = _("The following packages could not be installed:")
                table_list = TableList([""])
                table_list.show_column_names = False
                cache = apt.Cache()
                for name in KERNEL_META:
                    if name in cache:
                        pkg = cache[name]
                        if not pkg.is_installed:
                            table_list.values.append([name])
                    else:
                        table_list.values.append([name])
                self.info.append(table_list)
                return

        # Remove packages
        print_output("Removing obsolete packages")
        for removal in get_removals():
            if is_known_by_dpkg(removal):
                run_command('%s purge --yes %s' % (APT_GET, removal))

        # Autoremove packages
        print_output("Running autoremove to remove unused packages")
        run_command("%s --purge autoremove --yes" % APT_GET)

        # Clean cache (frees space)
        print_output("Running apt-get clean")
        run_command("%s clean" % APT_GET)

        # Run postinstall script
        if IS_LMDE:
            run_command("/usr/lib/linuxmint/mintupgrade/lmde.postinstall")
        else:
            run_command("/usr/lib/linuxmint/mintupgrade/mint.postinstall")

        # Update initramfs
        print_output("Running update-initramfs -u")
        run_command("update-initramfs -u")

        if os.path.exists("/usr/sbin/update-grub"):
            print_output("Running update-grub")
            run_command("update-grub")

        # Adjust Grub title
        if os.path.exists("/usr/share/ubuntu-system-adjustments/systemd/adjust-grub-title"):
            os.system("/usr/share/ubuntu-system-adjustments/systemd/adjust-grub-title")
        elif os.path.exists("/usr/share/debian-system-adjustments/systemd/adjust-grub-title"):
            os.system("/usr/share/debian-system-adjustments/systemd/adjust-grub-title")

        # Re-enable mintsystem
        os.system("crudini --set /etc/linuxmint/mintSystem.conf global enabled True")
        os.system("/usr/lib/linuxmint/mintsystem/mint-adjust.py")

        # Re-define localedef locales
        if IS_LMDE and os.path.exists(BACKUP_LOCALEDEF):
            with open(BACKUP_LOCALEDEF) as defs_file:
                for line in defs_file:
                    line = line.strip().replace("utf8", "UTF-8")
                    if line == "":
                        continue
                    locale = line.split(" ")[0]
                    if "." in locale:
                        short_locale, charmap = locale.split(".")
                        cmd = f"localedef -f {charmap} -i {short_locale} {locale}"
                        run_command(cmd)
                    else:
                        cmd = f"localedef -i {locale} {locale}"
                        run_command(cmd)
            os.unlink(BACKUP_LOCALEDEF)

        # Restore /etc/fstab if it was changed
        if not filecmp.cmp('/etc/fstab', BACKUP_FSTAB):
            os.system("cp /etc/fstab /etc/fstab.upgraded")
            os.system("cp %s /etc/fstab" % BACKUP_FSTAB)
            self.result = RESULT_INFO
            self.message = _("/etc/fstab was modified during the upgrade.")
            self.info.append(_("To ensure a successful boot, the upgrade tool restored your original /etc/fstab"))
            self.info.append(_("A copy of the modified file was saved as /etc/fstab.upgraded"))
        os.unlink(BACKUP_FSTAB)

        Path("/var/lib/linuxmint").mkdir(parents=True, exist_ok=True)
        Path(UPGRADE_DONE).touch()

if __name__ == "__main__":
    test = APTRepoCheck()
    test.do_run()
    print (test.message)
    for info in test.info:
        if isinstance(info, TableList):
            for value in info.values:
                print("   ", value)
        else:
            print(info)
