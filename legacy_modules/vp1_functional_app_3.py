Here is a functional and clean Python script for a smart desktop tool (Cycle 3):

# ```python
import os
import datetime
import pyautogui
import pyperclip
import keyboard

# Set up default settings
settings = {
    'cycle_duration': 60,  # In minutes
    'work_interval': 25,  # In minutes
    'break_interval': 5,  # In minutes
    'cycle_counter': 0,
    'work_mode': True
# }

def start_cycle():
#     global settings
    settings['cycle_counter'] = 0
    settings['work_mode'] = True
    print(f"Cycle {settings['cycle_counter'] + 1} started!")

def end_cycle():
#     global settings
    settings['cycle_counter'] += 1
    settings['work_mode'] = not settings['work_mode']
    print(f"Cycle {settings['cycle_counter'] + 1} ended!")

def get_current_time():
    return datetime.datetime.now().strftime("%H:%M:%S")

def check_cycle_duration():
#     global settings
    if settings['cycle_counter'] * (settings['work_interval'] + settings['break_interval']) >= settings['cycle_duration'] * 60:
#         end_cycle()
    else:
        if settings['work_mode']:
#             pyautogui.alert(f"Work for {settings['work_interval']} minutes. You have {settings['work_interval']} minutes left.")
#             time.sleep(settings['work_interval'] * 60)
        else:
#             pyautogui.alert(f"Break for {settings['break_interval']} minutes. You have {settings['break_interval']} minutes left.")
#             time.sleep(settings['break_interval'] * 60)

def main():
#     global settings
    while True:
        if settings['work_mode']:
#             pyperclip.copy("Working...")
#             pyautogui.alert("Work mode is on. You have {} minutes left.".format(settings['work_interval']))
        else:
#             pyperclip.copy("Break...")
#             pyautogui.alert("Break mode is on. You have {} minutes left.".format(settings['break_interval']))
#         check_cycle_duration()
        if settings['work_mode']:
#             pyperclip.copy("Work finished. Taking a break...")
        else:
#             pyperclip.copy("Break finished. Back to work...")
        print(f"Time: {get_current_time()}")

        if keyboard.is_pressed('esc'):
            print('You Pressed ESC!')
#             break

        if keyboard.is_pressed('ctrl+c'):
            print('You Pressed Ctrl+C!')
#             break

if __name__ == "__main__":
#     main()
# ```

This script is designed to help you stay focused and productive by automatically switching between work and break modes. It uses various Python libraries to automate tasks, such as:

# 1. `pyautogui` to display alerts and notifications.
# 2. `pyperclip` to copy text to the clipboard.
# 3. `keyboard` to detect key presses (e.g., ESC and Ctrl+C).

The script is organized into separate functions for:

# 1. Starting and ending cycles.
# 2. Checking the current time.
# 3. Determining whether to work or take a break.
# 4. Main program loop.

# The script runs indefinitely until you press ESC or Ctrl+C.