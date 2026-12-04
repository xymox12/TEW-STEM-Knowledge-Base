# Copy to env.local.ps1 and edit. env.local.ps1 is git-ignored.
# Keep each line as $env:NAME = 'value' so the Python tools can read it too.

$env:TEW_GAME_ROOT = 'C:\path\to\TheEvilWithin_stock'   # untouched copy of the game, read only
$env:TEW_LIVE_GAME = 'C:\path\to\TheEvilWithin'         # the install you play; writers target this
$env:TEW_WORK      = 'C:\path\to\stem_work'             # install ledgers, stock hashes, backups
