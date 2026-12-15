
ORIGIN = "Linux Mint 21.3 'Virginia'"
ORIGIN_CODENAME = "virginia"
ORIGIN_BASE_CODENAME = "jammy"

DESTINATION = "Linux Mint 22 'Wilma'"
DESTINATION_CODENAME = "wilma"
DESTINATION_BASE_CODENAME = "noble"

# Phase 1, Preparation (repositories still point to ORIGIN)
# ----------------------------------------------------------
# The CHECK_ lists are skipped if the repositories already point to DESTINATION

# The EDITION in /etc/linuxmint/info has to be one of these
SUPPORTED_EDITIONS = ["cinnamon", "mate", "xfce"]

# These have to be up-to-date
CHECK_UP_TO_DATE = ["mintupgrade", "apt", "dpkg", "linuxmint-keyring", "ubuntu-keyring", "mintsystem"]

# These cannot be installed
CHECK_ABSENT = ["ippusbxd"]

# These have to be installed
CHECK_PRESENT = ["os-prober"]


# Phase 2: Simulation and download (repositories now point to DESTINATION)
# ----------------------------------------------------------
# The dist-upgrade is simulated. None of these can be marked
# as removed during the simulation, otherwise the phase fails.
IMPORTANT_PACKAGES = [
    "mint-meta-cinnamon",
    "mint-meta-mate",
    "mint-meta-xfce",
    "xreader",
    "xed",
    "xviewer",
    "pix",
    "mintsystem",
    "metacity",
    "nemo-preview",
    "mintdrivers",
    "mintupdate",
    "mintsources",
    "mintinstall",
    "ubuntu-system-adjustments",
    "debian-system-adjustments",
    "cinnamon",
    "cinnamon-control-center",
    "cinnamon-session",
    "cinnamon-settings-daemon",
    "cinnamon-screensaver",
    "cjs",
    "nemo",
    "xfwm4",
    "mate-panel",
    "marco",
    "caja",
    "mate-settings-daemon",
    "xfce4-xapp-status-plugin",
    "gnome-calendar",
    "onboard",
    "lightdm",
    "slick-greeter",
    "plymouth"
]

# Phase 3: Upgrade.
# ----------------------------------------------------------
# And clean up.

# Right before the dist-upgrade, remove (not purge) these.
PACKAGES_PRE_REMOVALS = []

# After the dist-upgrade, installed packages which are no longer in any
# repository, and weren't orphans before the upgrade, are purged. Except,
# packages in this list are kept. Kernels are always kept.
NEW_ORPHANS_TO_KEEP = []

# After dist-upgrade and installing the meta.
# Install these packages.
PACKAGES_ADDITIONS = [
    "celluloid",
    "fonts-noto-core",
    "gnome-online-accounts-gtk",
    "hplip",
    "hypnotix",
    "pipewire-alsa",
    "pipewire-audio",
    "pipewire-pulse",
    "simple-scan",
    "systemd-timesyncd",
    "wireplumber",
    "xapp-jxl-thumbnailer",
    "xcvt",
    "yt-dlp",
    "zstd"
]

PACKAGES_ADDITIONS_CINNAMON = [
    "nemo-preview"
]

PACKAGES_ADDITIONS_MATE = []

PACKAGES_ADDITIONS_XFCE = []

# After the additions: kernel meta-packages to install, so the system
# follows the kernel series of DESTINATION. Installed without recommends.
# If one can't be installed, the upgrade stops with an error.
KERNEL_META = ["linux-generic"]


# Remove and purge these packages (if they exist).
PACKAGES_REMOVALS = [
    "gnome-font-viewer",
    "gnome-logs",
    "gstreamer1.0-pulseaudio",
    "ntp",
    "ntpdate",
    "postfix",
    "pulseaudio",
    "pulseaudio-module-bluetooth",
    "qt5ct",
    "redshift-gtk",
    "xfce4-statusnotifier-plugin",
    "xfce4-volumed",
    "youtube-dl"
]

PACKAGES_REMOVALS_CINNAMON = []

PACKAGES_REMOVALS_MATE = []

PACKAGES_REMOVALS_XFCE = []

