set +e
export PYTHONFAULTHANDLER=1
emit() {
  msg=$(tail -c 6000 "$2" | sed ':a;N;$!ba;s/%/%25/g;s/\r//g;s/\n/%0A/g')
  echo "::warning title=$1::$msg"
}
cat > /tmp/mini.py <<'EOF'
import tkinter as tk
from tkinter import ttk
r = tk.Tk()
s = ttk.Style(r)
s.theme_use('clam')
s.configure('Accent.TButton', background='#ff66aa', font=('DejaVu Sans', -14, 'bold'))
f = ttk.Frame(r)
f.pack()
bs = [ttk.Button(f, text=v, width=5) for v in ('25%', '50%', '75%', '100%')]
for b in bs:
    b.pack(side='left')
for b in bs:
    b.configure(style='Accent.TButton')
print('mini styles ok', tk.TkVersion, r.tk.call('info', 'patchlevel'))
r.update()
print('mini update ok')
r.after(2000, r.destroy)
r.mainloop()
EOF
xvfb-run -a timeout 20 python -X faulthandler /tmp/mini.py > mini.log 2>&1
echo "exit $?" >> mini.log
emit mini mini.log
xvfb-run -a timeout 25 python -X faulthandler app.py > full.log 2>&1
echo "exit $?" >> full.log
grep -n "File\|Thread\|thread\|Error\|error\|exit" full.log > full2.log
emit full full2.log
cat > /tmp/nospeed.py <<'EOF'
import sys
sys.path.insert(0, '.')
from bpm_analyzer import editor
editor.EditorPage._update_speed = lambda self: None
from bpm_analyzer.gui import main
main()
EOF
xvfb-run -a timeout 25 python -X faulthandler /tmp/nospeed.py > nospeed.log 2>&1
echo "exit $?" >> nospeed.log
grep -n "File\|Thread\|thread\|Error\|error\|exit" nospeed.log > nospeed2.log
emit nospeed nospeed2.log
fc-list : family | sort -u | head -40 > fonts.log
emit fonts fonts.log
exit 0
