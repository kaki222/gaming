# Changelog

## [2026-08-07]
- Added Range Mode to rifle-shooting-gallery: bullet drop, wind drift, and rifle zeroing. Targets spawn at real distances (50-400m); uses first-focal-plane mrad ballistics so BDC reticle holdover marks stay accurate at any range. Player selects zero before each round; wind gusts periodically. Tested headless: full round loop, scoring pipeline (aim -> holdover -> impact -> hit), and zero-selection UI all pass.
- Initial repository setup (README, .gitignore, CHANGELOG)
