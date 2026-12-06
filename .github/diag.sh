set +e
emit() {
  msg=$(tail -c 7000 "$2" | sed ':a;N;$!ba;s/%/%25/g;s/\r//g;s/\n/%0A/g')
  echo "::warning title=$1::$msg"
}
sudo apt-get install -y gdb > /dev/null 2>&1
xvfb-run -a timeout 60 gdb -batch -ex run -ex bt -ex "info sharedlibrary" --args python app.py > gdb.log 2>&1
grep -n "SIGSEGV\|^#[0-9] \|^#1[0-2] \|libXft\|libfontconfig\|libfreetype" gdb.log | head -40 > gdb2.log
emit gdb gdb2.log
cat > noemoji.conf <<'EOF'
<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "fonts.dtd">
<fontconfig>
  <include ignore_missing="yes">/etc/fonts/fonts.conf</include>
  <selectfont>
    <rejectfont>
      <glob>*NotoColorEmoji*</glob>
      <pattern><patelt name="family"><string>Noto Color Emoji</string></patelt></pattern>
    </rejectfont>
  </selectfont>
</fontconfig>
EOF
FONTCONFIG_FILE=$PWD/noemoji.conf fc-match "DejaVu Sans:charset=23f8" family > noemoji.log
FONTCONFIG_FILE=$PWD/noemoji.conf PYTHONFAULTHANDLER=1 xvfb-run -a timeout 20 python app.py >> noemoji.log 2>&1
echo "exit $?" >> noemoji.log
emit noemoji noemoji.log
exit 0
