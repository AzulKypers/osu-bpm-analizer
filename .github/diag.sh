set +e
emit() {
  msg=$(tail -c 7000 "$2" | sed ':a;N;$!ba;s/%/%25/g;s/\r//g;s/\n/%0A/g')
  echo "::warning title=$1::$msg"
}
sudo apt-get install -y gdb > /dev/null 2>&1
xvfb-run -a timeout 60 gdb -batch -ex run -ex bt -ex "info sharedlibrary" --args python app.py > gdb.log 2>&1
grep -n "^#\|SIGSEGV\|tk\|tcl\|Tk\|Xft\|fontconfig" gdb.log | grep -v "New Thread\|exited" | head -60 > gdb2.log
emit gdb gdb2.log
exit 0
