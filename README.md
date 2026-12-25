# HP Mode
HP mode provides an easy way to change the power mode of supported HP laptops, bypassing the HP app and operating primarily through a tray application. 

## Installation and Usage

### Release Executable (Preferred)
Download the latest release from the GitHub page. Then, run the executable as Administrator. This is necessary to have access to WMI and low-level functionality. 

The tray tool may automatically go to the overflow menu in the Windows tray bar, although it can be dragged out and pinned next to the WiFi symbol. To have the application run on startup, click the tray icon to go into the menu, and select the option "Open on system start". 

To change the mode of the device, click the tray tool to open the menu, and click the preferred mode. 

Automatic battery switching is available under "Power options". Enable "Battery switching", then choose a mode for "On Battery" and "Plugged In". HP Mode will automatically switch modes when the AC power state changes.

### Compile it Yourself
Download the repostory, install the dependencies, then run this command from root:
`uv run pyinstaller --noconfirm --clean --onefile --windowed --name hpmode --paths src --exclude-module tests --exclude-module hpmode.testing .\src\hpmode\__main__.py`
That will produce an executable, which you must then run as administrator.

## Supported Devices
The devices listed below are currently tested devices. The software may work on other HP devices, although it runs the risk of improper memory access. Use at your own risk. 

|        Laptop      |  Tested BIOS |Notes | 
|--------------------|--------      |-------|
| HP Spectre x360 16  (aa0xxx) |   F.15       |Author's device  |

If you have or are willing to test the software on more devices, please let me know in order to update the compatibility list and debug 
potential issues or quirks. 

## How It Works
At its core, the HP app works by editing certain memory addresses that then trigger a change in the system behavior, likely handled by the firmware and BIOS. HP Mode mimics this behavior, tapping into the same memory addresses and values to perform the same function of the HP app. 

The benefit of this is that it can constantly run a lightweight tray icon and app, without having to depend on HP's not-so-great first party application. The slow startup times for the app can be annoying, as can various bugs that it has, but this is able to get past all of those. 

Use **Open on system start** in the tray menu to have HP Mode launch automatically when you sign in to Windows. This option is off by default.

The one big issue is that editing memory addresses, even through WMI, handled by low-level systems on a device can be dangerous. BIOS/firmware changes, or even Windows-level updates, can edit this behavior and potentially lead to unintended consequences when using hpmode.

### Technical Details
Instead of directly touching memory, hpmode sends structured WMI command packets to the device firmware, and the BIOS/SMM/EC then translates those packets into internal registers and RAM writes that control the system behavior of integrated systems like fans and CPU thermal limiters. 

First, user-mode code opens `root\wmi` and queries `hpqBIntM`. Then, through packet marshalling, hpmode builds a `hpqBDataIn` packet with a Sign, Command, Command Type,  size, and hpqBData. That is then dispatched to either `hpqBIOSInt4` or `hpqBIOSInt0`, which results in direct control of the system performance mode. The benefit of this approach, which is also used in some capacity by the official HP app, is that the memory addresses of specific device models do not need to be hard coded because of the exposed interface that handled memory arbitration across variable system setups like memory offsets, BIOS versions, and EC firmwares. 

## Disclaimer
This app is not officially endorsed or supported by HP. Any issues or damage caused by this app to your device may void your warranty. For issues related to HP Mode, first create a GitHub issue in this repository - refrain from contacting HP support. 