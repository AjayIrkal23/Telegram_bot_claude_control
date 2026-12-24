# Puts the pictures for his phone together: bash send.sh   Reads ~/.cache/assist-work/design/shots, writes ../send/workbench.jpg and ../send/home-before-after.jpg
set -e
cd ~/.cache/assist-work/design/shots; OUT=/home/mercy/.claude/runs/20261223-virtual-pc/design2/send; T=$(mktemp -d ~/.cache/assist-work/design/send.XXXX)
G='#8b8d90'
magick montage -background "$G" -tile 6x1 -geometry 494x+8+8 w-home-phone.png w-screen-phone.png w-screen2-phone.png w-terminal-phone.png w-edit-phone.png w-files-phone.png $T/a.png
magick montage -background "$G" -tile 2x2 -geometry 1514x+8+8 w-home-desk.png w-screen-desk.png w-terminal-desk.png w-files-desk.png $T/b.png
magick $T/a.png $T/b.png -background "$G" -gravity center -append -resize 2400x -quality 90 $OUT/workbench.jpg
magick montage -background "$G" -tile 2x1 -geometry 780x+20+20 d3-home-phone.png w-home-phone.png -quality 92 $OUT/home-before-after.jpg
rm -r $T; identify $OUT/workbench.jpg $OUT/home-before-after.jpg; ls -la $OUT
