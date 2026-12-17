
ORIGIN = "LMDE 6 'Faye'"
ORIGIN_CODENAME = "faye"
ORIGIN_BASE_CODENAME = "bookworm"

DESTINATION = "LMDE 7 'Gigi'"
DESTINATION_CODENAME = "gigi"
DESTINATION_BASE_CODENAME = "trixie"

# Signed-By keyrings for the official sources converted to the DEB822 format
KEYRING_MINT = None
KEYRING_BASE = None
KEYRING_DBGSYM = None

# Phase 1, Preparation (repositories still point to ORIGIN)
# ----------------------------------------------------------
# The CHECK_ lists are skipped if the repositories already point to DESTINATION

# The EDITION in /etc/linuxmint/info has to be one of these
SUPPORTED_EDITIONS = ["cinnamon"]

# These have to be up-to-date
CHECK_UP_TO_DATE = ["mintupgrade", "apt", "dpkg", "linuxmint-keyring", "debian-keyring", "debian-archive-keyring", "mintsystem"]

# These cannot be installed
CHECK_ABSENT = []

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
PACKAGES_PRE_REMOVALS = [
    "redshift",
    "redshift-gtk",
]

# Then, upgrade these before all the other packages.
PACKAGES_UPGRADED_FIRST = [
    "systemd",
    "mintupdate",
    "aptkit",
]

# After the dist-upgrade, installed packages which are no longer in any
# repository, and weren't orphans before the upgrade, are purged. Except,
# packages in this list are kept. Kernels are always kept.
NEW_ORPHANS_TO_KEEP = [

]

# After dist-upgrade and installing the meta.
# Install these packages.
PACKAGES_ADDITIONS = [
    "aptkit",
    "captain",
    "celluloid",
    "dhcpcd-base",
    "ethtool",
    "fingwit",
    "firmware-ast",
    "firmware-ath9k-htc",
    "firmware-carl9170",
    "firmware-cavium",
    "firmware-cirrus",
    "firmware-intel-graphics",
    "firmware-intel-misc",
    "firmware-intel-sound",
    "firmware-marvell-prestera",
    "firmware-mediatek",
    "firmware-myricom",
    "firmware-netronome",
    "firmware-netxen",
    "firmware-nvidia-graphics",
    "firmware-siano",
    "fonts-noto-core",
    "fwupd-amd64-signed",
    "gnome-font-viewer",
    "gnome-online-accounts-gtk",
    "heif-thumbnailer",
    "hypnotix",
    "iio-sensor-proxy",
    "libgtk-4-bin",
    "libgtk-4-media-gstreamer",
    "mdadm",
    "simple-scan",
    "sysstat",
    "thin-provisioning-tools",
    "tree",
    "xcvt",
]

PACKAGES_ADDITIONS_CINNAMON = [
    "nemo-preview"
]

PACKAGES_ADDITIONS_MATE = []

PACKAGES_ADDITIONS_XFCE = []

# After the additions: kernel meta-packages to install, so the system
# follows the kernel series of DESTINATION. Installed without recommends.
# If one can't be installed, the upgrade stops with an error.
KERNEL_META = ["linux-image-amd64", "linux-headers-amd64"]


# Remove and purge these packages (if they exist).
PACKAGES_REMOVALS = [
    "aptdaemon",
    "gdebi",
    "gdebi-core",
    "gstreamer1.0-pulseaudio",
    "postfix",
    "synaptic",
]

PACKAGES_REMOVALS_CINNAMON = []

PACKAGES_REMOVALS_MATE = []

PACKAGES_REMOVALS_XFCE = []

