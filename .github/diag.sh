set +e
export PYTHONFAULTHANDLER=1
emit() {
  msg=$(tail -c 6000 "$2" | sed ':a;N;$!ba;s/%/%25/g;s/\r//g;s/\n/%0A/g')
  echo "::warning title=$1::$msg"
}
dpkg -s libxft2 | grep Version > glyphs.log
for h in 2009 2013 2014 2022 2026 2190 2191 2192 2193 2194 2197 21C4 21C5 2212 2248 2315 2316 2328 23EE 23F1 23F3 23F8 24D8 2588 25A0 25A6 25AE 25B2 25B6 25BC 25C0 25CF 25EB 25F7 2605 2669 266A 2699 270E 2713 2715 2717 2726 27F2 2B1A 30A4 30D6 30E9 1F680; do
  fam=$(fc-match "DejaVu Sans:charset=$h" family)
  out=$(xvfb-run -a timeout 10 python .github/glyph.py $h 2>&1 | tail -n 2 | tr '\n' ' ')
  echo "$h $fam | $out" >> glyphs.log
done
emit glyphs glyphs.log
exit 0
