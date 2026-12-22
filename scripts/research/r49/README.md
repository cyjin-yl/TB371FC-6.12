# r49 camera bring-up (WIP)

The r49 rear node has rotation 90 degrees (already present in the checked-in DTS generator); the front endpoint adds a 624 MHz link frequency. Neither change is a picture-quality acceptance signal.

The bring-up operator reported stable 30 fps from both cameras. HI1339 produced a nearly white processed image; exposure and Bayer/data format remain hypotheses. The rear frame was purple with little brightness variation; lens obstruction was not ruled out. Recheck the rear with the lens clear and compare controlled-light front raw frames before calling either camera usable.

The HI1339 driver-only patch is an opt-in research artifact; it is not wired into the build. It needs the matching locally derived hi1339_regs.h and device-local initialization input. Neither extracted tables nor OEM binaries, firmware, images, or captures are part of this delta. camxregs.py is the inspection tool for an owner-supplied local CamX module, not a source of redistributable firmware.

The r47 1080p H.264 hardware encode/decode was reported verified by the bring-up operator. Firefox playback is separate and is not verified here.
