Here is a functional and clean Python script for a smart desktop tool (Cycle 4):
# ```python
import tkinter as tk
from datetime import datetime

class Cycle4:
    def __init__(self, master):
        self.master = master
#         master.title("Cycle 4")
#         master.geometry("300x200")

        # Create a frame to hold the widgets
        self.frame = tk.Frame(master, bg="#f0f0f0")
        self.frame.pack(fill="both", expand=True)

        # Create a label to display the current time
        self.time_label = tk.Label(self.frame, text="00:00:00", font=("Helvetica", 24))
        self.time_label.pack(pady=10)

        # Create a button to toggle the cycle
        self.cycle_button = tk.Button(self.frame, text="Cycle On", command=self.toggle_cycle)
        self.cycle_button.pack(pady=10)

        # Initialize the cycle state
        self.is_cycle_on = False

    def toggle_cycle(self):
        if self.is_cycle_on:
            self.is_cycle_on = False
            self.cycle_button.config(text="Cycle On")
        else:
            self.is_cycle_on = True
            self.cycle_button.config(text="Cycle Off")

        # Update the time label to reflect the cycle state
        if self.is_cycle_on:
            self.time_label.config(text=datetime.now().strftime("%H:%M:%S"))
        else:
            self.time_label.config(text="00:00:00")

    def run(self):
        self.master.mainloop()

# Create the main window
root = tk.Tk()

# Create an instance of the Cycle4 class
cycle4 = Cycle4(root)

# Run the main event loop
# cycle4.run()
# ```
# This script creates a GUI with a label that displays the current time and a button to toggle the cycle state. The cycle state is stored in the `is_cycle_on` attribute, and the button text is updated accordingly. When the cycle is on, the label displays the current time, and when it's off, it displays "00:00:00".