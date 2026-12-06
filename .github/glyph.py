import sys
import tkinter as tk
from tkinter import ttk

ch = chr(int(sys.argv[1], 16))
r = tk.Tk()
s = ttk.Style(r)
s.theme_use('clam')
s.configure('A.TButton', font=('DejaVu Sans', -14, 'bold'))
b = ttk.Button(r, text=ch + ' x', width=5)
b.pack()
r.update()
b.configure(style='A.TButton')
r.update()
print('ok')
