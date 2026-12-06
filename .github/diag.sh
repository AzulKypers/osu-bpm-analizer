set +e
export PYTHONFAULTHANDLER=1
emit() {
  msg=$(tail -c 6000 "$2" | sed ':a;N;$!ba;s/%/%25/g;s/\r//g;s/\n/%0A/g')
  echo "::warning title=$1::$msg"
}
for m in theme theme_nomap player app_noplayer app_nothreads app_noplayer_nothreads; do
  xvfb-run -a timeout 25 python -X faulthandler .github/mini2.py $m > $m.log 2>&1
  echo "exit $?" >> $m.log
  grep -v "^  File \"/opt" $m.log | head -c 2500 > $m.2.log
  emit $m $m.2.log
done
exit 0
