# Scripted screen recording of the eoepca CLI demo, live against develop.
#
#   cd eoepca-client/demo && vhs demo.tape
#
# Runs every command for real against develop.eoepca.org and renders
# eoepca-cli-demo.mp4. Requires vhs (go install github.com/charmbracelet/vhs@latest),
# ttyd, ffmpeg, chafa, jq, and an up-to-date `eoepca` on PATH.
# If the platform is down, use demo-mock.tape instead.

Output eoepca-cli-demo.mp4

Require eoepca
Require chafa
Require jq

Set Shell "bash"
Set FontSize 20
Set Width 1600
Set Height 900
Set Padding 30
Set Theme "Catppuccin Mocha"
Set TypingSpeed 35ms
Set WaitTimeout 120s
Set WaitPattern /^\$ ?$/

# --- Hidden setup: clean prompt, logged out, no leftovers from earlier runs ---
Hide
Type "export PS1='$ ' PATH=$HOME/.local/bin:$PATH" Enter
Type "rm -f thumbnail.jpg iceland.png ndvi.png" Enter
Type "eoepca logout >/dev/null" Enter
Type "clear" Enter
Wait
Show

Source demo-steps.tape

# --- Hidden teardown ---
Hide
Type "rm -f thumbnail.jpg iceland.png ndvi.png; eoepca logout >/dev/null" Enter
Wait
