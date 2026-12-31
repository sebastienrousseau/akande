# Changelog

## [0.0.17](https://github.com/sebastienrousseau/akande/compare/v0.0.16...v0.0.17)


### Bug Fixes

* with AKANDE_MEMORY on, Mem0 no longer sends data about its use to its makers; `MEM0_TELEMETRY=True` switches it on

## [0.0.16](https://github.com/sebastienrousseau/akande/compare/v0.0.15...v0.0.16)


### Features

* `akande data delete` also covers the saved answers, the briefings, audio files and logs of each day, and the history of Mem0; what names no user and may be somebody else's stays and is named, and `--unnamed` deletes it too


### Bug Fixes

* a mistyped command, such as `akande delte`, is an error with status 2 that names the nearest command; it started a conversation before. A mistyped option is an error too
* with AKANDE_MEMORY on, opening the long-term memory no longer erases it: Mem0 emptied `/tmp/qdrant` at each start, also for `data export` and `data delete`. The memories are in `~/.mem0/qdrant` now
* CITATION.cff names the current version, and a test compares all places that name it

## [0.0.15](https://github.com/sebastienrousseau/akande/compare/v0.0.14...v0.0.15) (2026-12-12)


### Features

* add a manual page, akande(1), and list `--version` and `--classic` in `--help`
* sign release tags with scripts/release.sh ([ef7af3d](https://github.com/sebastienrousseau/akande/commit/ef7af3dc12586a2a3b95ef7aec722510ad24ec57))
* sign release tags with scripts/release.sh ([84a86ba](https://github.com/sebastienrousseau/akande/commit/84a86ba28beb86b70dd50c60ed43ee610d8e7a11))


### Bug Fixes

* `akande data export` and `data delete` cover the conversations of every day, not only of today; what cannot be read or deleted is named, and the status is 1
* per-provider default models and AKANDE_MODEL ([c62d18b](https://github.com/sebastienrousseau/akande/commit/c62d18be13b658b91dfb512215c2bf04721d53a0))


### Documentation

* **ci:** describe release-please's narrower role ([010b146](https://github.com/sebastienrousseau/akande/commit/010b1463d8b08b66935156143d9c4880d4f2b45c))
* describe the signed release flow ([2781829](https://github.com/sebastienrousseau/akande/commit/27818299c6e52f6229ac7a17219ea67e50ef724b))

## [0.0.14](https://github.com/sebastienrousseau/akande/compare/v0.0.13...v0.0.14) (2026-12-06)


### Features

* add glama.json and Glama score badge ([2bc184a](https://github.com/sebastienrousseau/akande/commit/2bc184ad48a54bf1dc622a672a591a2ed4a1250a))
* **mcp:** say what each tool returns and when ([a8c4fc1](https://github.com/sebastienrousseau/akande/commit/a8c4fc127ec6e3879a4757b8f5049ea1c363b4af))
* **v0.0.14:** add glama.json and Glama badge ([61c9c16](https://github.com/sebastienrousseau/akande/commit/61c9c167bc1bc8a26a0803e34ce90634a8083c24))


### Bug Fixes

* **mcp:** publish registry tool arguments ([f1aee9a](https://github.com/sebastienrousseau/akande/commit/f1aee9afcc99e8cd133e4819792b9e9616493569))
* **mcp:** publish tool arguments, describe results ([4b45100](https://github.com/sebastienrousseau/akande/commit/4b45100c88756be77a2b8bed52a9d02451503527))

## [0.0.13](https://github.com/sebastienrousseau/akande/compare/v0.0.12...v0.0.13) (2026-12-01)


### Features

* migrate Google provider to google-genai ([1353a96](https://github.com/sebastienrousseau/akande/commit/1353a9648ecbc4698532b7a55615818012ae6ec2))
* release iteration v0.0.13 ([561ab1f](https://github.com/sebastienrousseau/akande/commit/561ab1f31f5c0ccc55a5cc02469d400b9fa0744a))
* **v0.0.13:** release iteration ([e1dedae](https://github.com/sebastienrousseau/akande/commit/e1dedae5ddf4196fb8b49ae8fbe9820a2d13b224))


### Refactors

* enforce McCabe complexity ceiling &lt;= 10 ([c374af0](https://github.com/sebastienrousseau/akande/commit/c374af080cece4001a23fedbbfd808e60b6943f1))


### Documentation

* sync Homebrew formula and contributor gates ([5f4b4ba](https://github.com/sebastienrousseau/akande/commit/5f4b4ba04709d0c645907c54f3da8389b4f46ef3))

## [0.0.12](https://github.com/sebastienrousseau/akande/compare/v0.0.11...v0.0.12) (2026-12-01)


### Features

* release iteration v0.0.12 ([15dcc59](https://github.com/sebastienrousseau/akande/commit/15dcc59187512e86868bf5c3c3bc4c2ada2b93b4))
* **v0.0.12:** release iteration ([db46b16](https://github.com/sebastienrousseau/akande/commit/db46b16ae1f66614c891cf04b6a62532caf42885))

## [0.0.11](https://github.com/sebastienrousseau/akande/compare/v0.0.10...v0.0.11) (2026-10-30)


### ⚠ BREAKING CHANGES

* **deps:** akande no longer supports Python 3.10.

### Features

* release iteration v0.0.11 ([#102](https://github.com/sebastienrousseau/akande/issues/102)) ([80c0059](https://github.com/sebastienrousseau/akande/commit/80c00598e5ada8ceeaddf89e2075ac1e6f2338c7))


### Bug Fixes

* **deps:** floor pillow at 13.0.0 and certifi at 2026.10.19, require Python 3.11 ([#114](https://github.com/sebastienrousseau/akande/issues/114)) ([bd88f4b](https://github.com/sebastienrousseau/akande/commit/bd88f4b396726a5efdfdbab44e4dbdbde3db02f9))

## [0.0.10](https://github.com/sebastienrousseau/akande/compare/v0.0.9...v0.0.10) (2026-10-08)


### Features

* **v0.0.10:** release iteration ([#100](https://github.com/sebastienrousseau/akande/issues/100)) ([bf1144c](https://github.com/sebastienrousseau/akande/commit/bf1144c7233a4ee63888b8362064b7457b5ba548))

## [0.0.9](https://github.com/sebastienrousseau/akande/compare/v0.0.8...v0.0.9) (2026-10-08)


### Features

* release iteration 0.0.9 ([22987d6](https://github.com/sebastienrousseau/akande/commit/22987d63562b02d45c2e673584c901e802cd2266))

## [0.0.8](https://github.com/sebastienrousseau/akande/compare/v0.0.7...v0.0.8) (2026-10-06)


### Features

* add multi-provider LLM abstraction with 10 provider adapters ([e941e3c](https://github.com/sebastienrousseau/akande/commit/e941e3c896ffcb5154c444b585895becbc1ffc41))
* **akande:** :art: v0.0.3 ([a4cc6f6](https://github.com/sebastienrousseau/akande/commit/a4cc6f64861bd7be1384313037a1e1cf8e35cf43))
* **akande:** :art: v0.0.4 ([4135663](https://github.com/sebastienrousseau/akande/commit/413566311552582a6b04f1631773b7b8fe8b8138))
* **akande:** :sparkles: commented out pytest ([2117485](https://github.com/sebastienrousseau/akande/commit/211748594cad2155020e3fa3033726b3138506fd))
* **akande:** :sparkles: Initial commit v0.0.1 ([a2b20da](https://github.com/sebastienrousseau/akande/commit/a2b20dae076f4010ed77fd4e89c5f59bc04c124c))
* **akande:** :sparkles: v0.0.2 ([6f86d44](https://github.com/sebastienrousseau/akande/commit/6f86d443f7b511b556553063ab16297b51f5991a))
* multi-provider LLM abstraction (10 providers) ([f8ac400](https://github.com/sebastienrousseau/akande/commit/f8ac40016efc907bc34535b8bb9734569bbfdeaa))
* **tui+design-system:** numbered menu redesign and final CSS tokenisation ([d963866](https://github.com/sebastienrousseau/akande/commit/d9638668f512b32babea59e3eece875d1a09e5a7))
* **tui:** Apple HIG dark theme, export modal, history screen, and accessibility ([42e87b3](https://github.com/sebastienrousseau/akande/commit/42e87b3a6c53f6de8048e0625615c465d46481c3))
* **v0.0.5:** Apple Messages-style Web UI, security hardening, TUI, and budgets ([bf5900b](https://github.com/sebastienrousseau/akande/commit/bf5900bdcfa6d7c7e3a3f30952ba4002cf1d8ff7))
* **v0.0.6-dev.10:** fresh-install regression suite + akande --help fix ([bdbea87](https://github.com/sebastienrousseau/akande/commit/bdbea875c3b8a024531609912ea94cc4f2b1c4dc))
* **v0.0.6-dev.1:** foundation green — CI gates, deps, auth, Docker, docs ([d2f1944](https://github.com/sebastienrousseau/akande/commit/d2f194419f8fa7fb7f369b59952fb94d98e9f1b2))
* **v0.0.6-dev.2:** Track B foundation — streaming, SSE, multi-turn store ([5e2953a](https://github.com/sebastienrousseau/akande/commit/5e2953a662d2075378497eb1d4cd0a66a2fe57cb))
* **v0.0.6-dev.3:** Track E foundation — EU AI Act Article 50 controls ([442d291](https://github.com/sebastienrousseau/akande/commit/442d291d20c82b34d7486e205fdd9e2a2a7ac485))
* **v0.0.6-dev.4:** Track B continuation — multi-turn, memory, telemetry ([38d925b](https://github.com/sebastienrousseau/akande/commit/38d925b3c34e618d2f05b421787b5e94856668ea))
* **v0.0.6-dev.5:** Track B closure + AudioSeal — TTS bytes, watermark, redaction ([453d729](https://github.com/sebastienrousseau/akande/commit/453d7296537e38dcd12423cb5d30c3db4373d4bf))
* **v0.0.6-dev.6:** Track C foundation — offline mode, tools, MCP ([45b73fe](https://github.com/sebastienrousseau/akande/commit/45b73fe36d7d5b0ace48d4e5c0694aa639360d11))
* **v0.0.6-dev.7:** Tracks A+B+C closure — STT, router, tools-in-SSE, S2S, pipeline ([0696d21](https://github.com/sebastienrousseau/akande/commit/0696d21f3ebed0445a962be56badcb3e8383dbe6))
* **v0.0.6-dev.8:** Track D foundation — skills, consent policy, CLI ([9f26358](https://github.com/sebastienrousseau/akande/commit/9f26358147e48d0382396b64164cea5a034e9c46))
* **v0.0.6-dev.9:** Track F foundation — installers, benches, HF Space, audit, release-please ([0671fc3](https://github.com/sebastienrousseau/akande/commit/0671fc30109840c6bb9e736c7dba0233189848df))
* **v0.0.6:** TUI redesign with Apple HIG alignment and feature parity ([df785cd](https://github.com/sebastienrousseau/akande/commit/df785cda82bfbeef01f3b4f2fd44ea24d89b1868))
* **v0.0.7:** release iteration - Bubble Tea TUI, SSE streaming, input hardening, CVE fixes ([#39](https://github.com/sebastienrousseau/akande/issues/39)) ([6a039c6](https://github.com/sebastienrousseau/akande/commit/6a039c65b6dd64d100cc3ad10773daced9c9f21c))
* **v0.0.8:** release iteration - bump version and CVE resolution ([#96](https://github.com/sebastienrousseau/akande/issues/96)) ([9960725](https://github.com/sebastienrousseau/akande/commit/9960725cd0d3e5227c6fc6b8d81333bbd76085c6))


### Bug Fixes

* **akande:** :ambulance: ./setup.py:64:1: W391 blank line at end of file ([5693ba5](https://github.com/sebastienrousseau/akande/commit/5693ba5a728a04bee1c604beb1347bba37f6dfcb))
* **akande:** :ambulance: ci fixes ([610f1c3](https://github.com/sebastienrousseau/akande/commit/610f1c311b00ef66fa2709648a3c7d2d5bf70d32))
* **akande:** :ambulance: flake8 and black fixes ([c6e21da](https://github.com/sebastienrousseau/akande/commit/c6e21da85d174e6136669f283a99f17df131f5fd))
* **akande:** :ambulance: flake8 warning ([4316dd5](https://github.com/sebastienrousseau/akande/commit/4316dd50dd40b16b11d306edf0026221b91100b9))
* **akande:** :bug: Add conditional dependencies ([a9e11b9](https://github.com/sebastienrousseau/akande/commit/a9e11b90896149af79d3ebe9c78bb842b3f1ec5b))
* **akande:** :bug: fixed ci ([9759849](https://github.com/sebastienrousseau/akande/commit/97598494b39abcb3e022059eae505ed497a691ec))
* **akande:** :sparkles: ci updates ([e588ab9](https://github.com/sebastienrousseau/akande/commit/e588ab9ec19acd629305dd26733eb3ba9014eafd))
* **akande:** :sparkles: flake8 warning ([cd87cab](https://github.com/sebastienrousseau/akande/commit/cd87cabff0c8eaa731c4f6d81f3de499a4ed2d30))
* apply Euxis fleet audit fixes for security, performance, and reliability ([5ed2e6a](https://github.com/sebastienrousseau/akande/commit/5ed2e6aa57eef5c0672bdf2d10e49f011a34058f))
* **ci:** modernise CI pipeline for v0.0.5 release ([578c9d5](https://github.com/sebastienrousseau/akande/commit/578c9d5cbc09f90cb7db30472f56fd9b2ee2dbf9))
* **ci:** use python3-all-dev for Ubuntu 24.04 compatibility ([86bc44c](https://github.com/sebastienrousseau/akande/commit/86bc44cf380ef7341b42aead08a539b09eff170f))
* **deps:** bump httpcore 1.0.3→1.0.9 and httpx 0.26.0→0.28.1 ([a850491](https://github.com/sebastienrousseau/akande/commit/a850491c4644fa2e043d7b6dd3b61baafa583201))
* **deps:** patch 22 Dependabot security vulnerabilities ([efd4fcb](https://github.com/sebastienrousseau/akande/commit/efd4fcbf4836c2d76bc912b5b451e901e9528044))
* **deps:** reconcile rebase — drop duplicate dev extras and strict mypy ([24c23ed](https://github.com/sebastienrousseau/akande/commit/24c23eddf3838875befa34e398d594af92eb8b87))
* **design-system:** add border-thin, radius-tight tokens and typing reduced-motion ([4971516](https://github.com/sebastienrousseau/akande/commit/4971516fce175985074784440ea5c8fc6b2f3324))
* **design-system:** fix semantic token misuse and tokenise layout constraints ([e3a0672](https://github.com/sebastienrousseau/akande/commit/e3a06720fe61133cc78eb5dfd2958617823926c5))
* **design-system:** fully tokenise typography, sizing, and structural CSS values ([7854998](https://github.com/sebastienrousseau/akande/commit/785499867add4140b538cd4a01badfd3a80e1765))
* **design-system:** tokenise all hardcoded values, enhance focus and reduced-motion ([96c5bd0](https://github.com/sebastienrousseau/akande/commit/96c5bd05138a84e666876e7147d80f7bd5fa87f8))
* **design-system:** tokenise content-max and consolidate focus styles ([d851bb6](https://github.com/sebastienrousseau/akande/commit/d851bb65e02ccb65e14c3693c8223def37db7414))
* **design-system:** tokenise motion durations and font-weight values ([a6ef66c](https://github.com/sebastienrousseau/akande/commit/a6ef66cb90d81fc2f26be3e6350819af3ec5f405))
* **lint:** resolve flake8 errors in akande, tui, and tests ([dfdf90d](https://github.com/sebastienrousseau/akande/commit/dfdf90d7597c81759a31f77d76c668d294290fb6))
* resolve Euxis content, usability, and accuracy audit findings ([4351e78](https://github.com/sebastienrousseau/akande/commit/4351e78b89ebcca4b4b116d0feba4255cc92e3ab))
* resolve flake8 lint errors for CI ([0b3f699](https://github.com/sebastienrousseau/akande/commit/0b3f699ecb9605ef88041304814af201ec3dd6fd))
* **tui:** revert to plain number shortcuts, remove input auto-focus ([f7d3212](https://github.com/sebastienrousseau/akande/commit/f7d3212a044b293320b657c694821466801f600b))
* **tui:** use Alt+number shortcuts so keys work while input is focused ([b81ff5c](https://github.com/sebastienrousseau/akande/commit/b81ff5c9b797940edc618ab216dd965d7b53a1d6))
* **v0.0.6-dev.16:** mypy unused-ignore in provider strict islands ([7f5a10f](https://github.com/sebastienrousseau/akande/commit/7f5a10fb36376f70698f9aaa00dff24af5bc1002))


### Documentation

* add system dependency steps to install guide and remove broken CONTRIBUTING.md link ([5a0cce0](https://github.com/sebastienrousseau/akande/commit/5a0cce06cef012b0c0341fc78a38863a8756785f))
* bump version to 0.0.5 and fix docs voice/tone issues ([4eb24b7](https://github.com/sebastienrousseau/akande/commit/4eb24b7e3fbadb91ca474d94d6799c5eeaff4c12))
* rewrite "Why Àkàndé?" with Apple-style product narrative ([3fba317](https://github.com/sebastienrousseau/akande/commit/3fba317a59aff605447a8f23006d77ca65250834))
* rewrite README with product narrative and consolidate packaging ([854cadd](https://github.com/sebastienrousseau/akande/commit/854caddefc1f66584fcd1c223d8fd34f0dbe1736))
* **v0.0.6-dev.20:** README QA pass — align style + refresh content ([7b1a603](https://github.com/sebastienrousseau/akande/commit/7b1a60311b9e946334dc5d7cbacdf2850e91ceaa))
* **v0.0.6-dev.21:** swap logo CDN to cloudcdn.pro SVG ([39a3c85](https://github.com/sebastienrousseau/akande/commit/39a3c856f72b8ee33f2660310dde29bdd9319035))

## [0.0.6](https://github.com/sebastienrousseau/akande/compare/v0.0.5...v0.0.6) (2026-06-15)


### Features

* **tui+design-system:** numbered menu redesign and final CSS tokenisation ([d963866](https://github.com/sebastienrousseau/akande/commit/d9638668f512b32babea59e3eece875d1a09e5a7))
* **tui:** Apple HIG dark theme, export modal, history screen, and accessibility ([42e87b3](https://github.com/sebastienrousseau/akande/commit/42e87b3a6c53f6de8048e0625615c465d46481c3))
* **v0.0.5:** Apple Messages-style Web UI, security hardening, TUI, and budgets ([bf5900b](https://github.com/sebastienrousseau/akande/commit/bf5900bdcfa6d7c7e3a3f30952ba4002cf1d8ff7))
* **v0.0.6-dev.10:** fresh-install regression suite + akande --help fix ([bdbea87](https://github.com/sebastienrousseau/akande/commit/bdbea875c3b8a024531609912ea94cc4f2b1c4dc))
* **v0.0.6-dev.1:** foundation green — CI gates, deps, auth, Docker, docs ([d2f1944](https://github.com/sebastienrousseau/akande/commit/d2f194419f8fa7fb7f369b59952fb94d98e9f1b2))
* **v0.0.6-dev.2:** Track B foundation — streaming, SSE, multi-turn store ([5e2953a](https://github.com/sebastienrousseau/akande/commit/5e2953a662d2075378497eb1d4cd0a66a2fe57cb))
* **v0.0.6-dev.3:** Track E foundation — EU AI Act Article 50 controls ([442d291](https://github.com/sebastienrousseau/akande/commit/442d291d20c82b34d7486e205fdd9e2a2a7ac485))
* **v0.0.6-dev.4:** Track B continuation — multi-turn, memory, telemetry ([38d925b](https://github.com/sebastienrousseau/akande/commit/38d925b3c34e618d2f05b421787b5e94856668ea))
* **v0.0.6-dev.5:** Track B closure + AudioSeal — TTS bytes, watermark, redaction ([453d729](https://github.com/sebastienrousseau/akande/commit/453d7296537e38dcd12423cb5d30c3db4373d4bf))
* **v0.0.6-dev.6:** Track C foundation — offline mode, tools, MCP ([45b73fe](https://github.com/sebastienrousseau/akande/commit/45b73fe36d7d5b0ace48d4e5c0694aa639360d11))
* **v0.0.6-dev.7:** Tracks A+B+C closure — STT, router, tools-in-SSE, S2S, pipeline ([0696d21](https://github.com/sebastienrousseau/akande/commit/0696d21f3ebed0445a962be56badcb3e8383dbe6))
* **v0.0.6-dev.8:** Track D foundation — skills, consent policy, CLI ([9f26358](https://github.com/sebastienrousseau/akande/commit/9f26358147e48d0382396b64164cea5a034e9c46))
* **v0.0.6-dev.9:** Track F foundation — installers, benches, HF Space, audit, release-please ([0671fc3](https://github.com/sebastienrousseau/akande/commit/0671fc30109840c6bb9e736c7dba0233189848df))
* **v0.0.6:** TUI redesign with Apple HIG alignment and feature parity ([df785cd](https://github.com/sebastienrousseau/akande/commit/df785cda82bfbeef01f3b4f2fd44ea24d89b1868))


### Bug Fixes

* **deps:** reconcile rebase — drop duplicate dev extras and strict mypy ([24c23ed](https://github.com/sebastienrousseau/akande/commit/24c23eddf3838875befa34e398d594af92eb8b87))
* **design-system:** add border-thin, radius-tight tokens and typing reduced-motion ([4971516](https://github.com/sebastienrousseau/akande/commit/4971516fce175985074784440ea5c8fc6b2f3324))
* **design-system:** fix semantic token misuse and tokenise layout constraints ([e3a0672](https://github.com/sebastienrousseau/akande/commit/e3a06720fe61133cc78eb5dfd2958617823926c5))
* **design-system:** fully tokenise typography, sizing, and structural CSS values ([7854998](https://github.com/sebastienrousseau/akande/commit/785499867add4140b538cd4a01badfd3a80e1765))
* **design-system:** tokenise all hardcoded values, enhance focus and reduced-motion ([96c5bd0](https://github.com/sebastienrousseau/akande/commit/96c5bd05138a84e666876e7147d80f7bd5fa87f8))
* **design-system:** tokenise content-max and consolidate focus styles ([d851bb6](https://github.com/sebastienrousseau/akande/commit/d851bb65e02ccb65e14c3693c8223def37db7414))
* **design-system:** tokenise motion durations and font-weight values ([a6ef66c](https://github.com/sebastienrousseau/akande/commit/a6ef66cb90d81fc2f26be3e6350819af3ec5f405))
* **lint:** resolve flake8 errors in akande, tui, and tests ([dfdf90d](https://github.com/sebastienrousseau/akande/commit/dfdf90d7597c81759a31f77d76c668d294290fb6))
* **tui:** revert to plain number shortcuts, remove input auto-focus ([f7d3212](https://github.com/sebastienrousseau/akande/commit/f7d3212a044b293320b657c694821466801f600b))
* **tui:** use Alt+number shortcuts so keys work while input is focused ([b81ff5c](https://github.com/sebastienrousseau/akande/commit/b81ff5c9b797940edc618ab216dd965d7b53a1d6))
* **v0.0.6-dev.16:** mypy unused-ignore in provider strict islands ([7f5a10f](https://github.com/sebastienrousseau/akande/commit/7f5a10fb36376f70698f9aaa00dff24af5bc1002))


### Documentation

* add system dependency steps to install guide and remove broken CONTRIBUTING.md link ([5a0cce0](https://github.com/sebastienrousseau/akande/commit/5a0cce06cef012b0c0341fc78a38863a8756785f))
* **v0.0.6-dev.20:** README QA pass — align style + refresh content ([7b1a603](https://github.com/sebastienrousseau/akande/commit/7b1a60311b9e946334dc5d7cbacdf2850e91ceaa))
* **v0.0.6-dev.21:** swap logo CDN to cloudcdn.pro SVG ([39a3c85](https://github.com/sebastienrousseau/akande/commit/39a3c856f72b8ee33f2660310dde29bdd9319035))
