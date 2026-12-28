# Scripted screen recording of the eoepca CLI demo, with the platform mocked.
#
#   cd eoepca-client/demo && vhs demo-mock.tape
#
# Same steps as demo.tape, but `eoepca` resolves to mock/eoepca: the real CLI
# with network calls replaced by fixtures captured from real develop runs
# (mock/fixtures/). Use when develop.eoepca.org is unavailable.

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

# --- Hidden setup: clean prompt, mocked eoepca first on PATH, logged out ---
Hide
Type "export PS1='$ ' PATH=$PWD/mock:$HOME/.local/bin:$PATH" Enter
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
