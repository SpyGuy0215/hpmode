# HP Mode
HP mode provides an easy way to change the power mode of supported HP laptops, bypassing the HP app and operating primarily through a tray application. 

## Supported Devices
The devices listed below are currently tested devices. The software may work on other HP devices, although it runs the risk of improper memory access. Use at your own risk. 

|        Laptop      |  Tested BIOS |Notes | 
|--------------------|--------      |-------|
| HP Spectre x360 16  (aa0xxx) |   F.15       |Author's device  |

If you have or are willing to test the software on more devices, let me know!

## How It Works
At its core, the HP app works by editing certain memory addresses that then trigger a change in the system behavior, likely handled by the firmware and BIOS. HP Mode mimics this behavior, tapping into the same memory addresses and values to perform the same function of the HP app. 

The benefit of this is that it can constantly run a lightweight tray icon and app, without having to depend on HP's not-so-great first party application. The slow startup times for the app can be annoying, as can various bugs that it has, but this is able to get past all of those. 

Use **Open on system start** in the tray menu to have HP Mode launch automatically when you sign in to Windows. This option is off by default.

The one big issue is that directly editing memory addresses handled by low-level systems on a device can be dangerous. BIOS/firmware changes, or even Windows-level updates, can edit this behavior and potentially lead to unintended consequences when using HP Mode.

### Technical Details

## Disclaimer
This app is not officially endorsed or supported by HP. Any issues or damage caused by this app to your device may void your warranty. For issues related to HP Mode, first create a GitHub issue in this repository - refrain from contacting HP support. 