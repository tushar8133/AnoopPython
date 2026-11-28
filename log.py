from tkinter import scrolledtext
from window import window

class Log:
    def __init__(self, container, pos=None, mode="pack", **grid_options):
        self.widget = scrolledtext.ScrolledText(container, wrap="none")

        if mode == "grid":
            options = {"sticky": "nsew", "padx": 20, "pady": (10, 20)}
            options.update(grid_options)
            self.widget.grid(**options)
        else:
            self.widget.pack(side="bottom", fill="both", expand=True, padx=20, pady=(10, 20))

        self.widget['state'] = 'disabled'
    
    def text(self, x='', y=''):
        x = x.rstrip('\\n\n')
        y = y.rstrip('\\n\n')
        self.widget['state'] = 'normal'
        self.widget.yview_pickplace("end")
        all = str(x) + str(y) + '\n'
        self.widget.insert('end', all)
        self.widget['state'] = 'disabled'
        # window.update()
        # window.update_idletasks()
