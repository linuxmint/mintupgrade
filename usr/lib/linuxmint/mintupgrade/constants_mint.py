
ORIGIN = "Linux Mint 22.3 'Zena'"
ORIGIN_CODENAME = "zena"
ORIGIN_BASE_CODENAME = "noble"

DESTINATION = "Linux Mint 27 'Adrien'"
DESTINATION_CODENAME = "adrien"
DESTINATION_BASE_CODENAME = "resolute"

# Signed-By keyrings for the official sources converted to the DEB822 format
KEYRING_MINT = "/etc/apt/trusted.gpg.d/linuxmint-keyring.gpg"
KEYRING_BASE = "/usr/share/keyrings/ubuntu-archive-keyring.gpg"
KEYRING_DBGSYM = "/usr/share/keyrings/ubuntu-dbgsym-keyring.gpg"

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
    "cjs",
    "nemo",
    "xfwm4",
    "mate-panel",
    "marco",
    "caja",
    "mate-settings-daemon",
    "xfce4-xapp-status-plugin",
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

# Then, upgrade these before all the other packages.
PACKAGES_UPGRADED_FIRST = [
    "systemd",
    "mintupdate",
    "aptkit",
]

# After the dist-upgrade, installed packages which are no longer in any
# repository, and weren't orphans before the upgrade, are purged. Except,
# packages in this list are kept. Kernels are always kept.
NEW_ORPHANS_TO_KEEP = []

# After dist-upgrade and installing the meta.
# Install these packages.
PACKAGES_ADDITIONS = [
    "breeze-icon-theme",
    "clockenstein-calendar",
    "clockenstein-clocks",
    "clockenstein-notification-agent",
    "fastfetch",
    "fonts-liberation-sans-narrow",
    "heif-thumbnailer",
    "iw",
    "libheif-plugin-aomenc",
    "qt6-gtk-platformtheme",
    "sysstat",
    "thin-provisioning-tools",
    "tree",
    "xenity",
    "xepub"
]

PACKAGES_ADDITIONS_CINNAMON = [
    "libdecor-0-plugin-1-gtk",
    "superlight",
    "unfold",
    "velocitty"
]

PACKAGES_ADDITIONS_MATE = [
    "mate-calc",
    "superlight"
]

PACKAGES_ADDITIONS_XFCE = [
    "labwc",
    "mate-polkit",
    "unfold",
    "xfce-polkit"
]

# After the additions: kernel meta-packages to install, so the system
# follows the kernel series of DESTINATION. Installed without recommends.
# If one can't be installed, the upgrade stops with an error.
KERNEL_META = ["linux-generic"]


# Remove and purge these packages (if they exist).
PACKAGES_REMOVALS = [
    "aptdaemon",
    "aptdaemon-data",
    "gnome-calendar",
    "gnome-online-accounts-gtk",
    "grub-common",
    "isc-dhcp-client",
    "isc-dhcp-common",
    "policykit-1-gnome",
    "python3-aptdaemon",
    "python3-aptdaemon.gtk3widgets",
    "xserver-xorg-video-vmware"
]

PACKAGES_REMOVALS_CINNAMON = [
    "baobab",
    "cinnamon-screensaver",
    "file-roller",
    "gnome-power-manager",
    "gnome-screenshot",
    "gnome-system-monitor",
    "gnome-terminal",
    "nemo-fileroller",
    "yelp"
]

PACKAGES_REMOVALS_MATE = [
    "gnome-calculator",
    "gnome-system-tools",
    "mate-system-monitor"
]

PACKAGES_REMOVALS_XFCE = [
    "baobab",
    "file-roller",
    "mugshot",
    "yelp"
]

