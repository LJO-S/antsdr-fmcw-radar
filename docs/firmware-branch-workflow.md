# Firmware submodule branch workflow

How branches, submodules, gitlinks work across firmware stack. Agreed workflow for custom PL fabric work. Written 2026-07-23.

## The stack

Four nested repos. All forks owned by LJO-S. All have `e200-custom` as integration branch:

```
antsdr-fmcw-radar                      (this repo)
 -> firmware/          = LJO-S/antsdr-fw-patch      branch e200-custom
     -> plutosdr-fw/   = LJO-S/adi-plutosdr-fw      branch e200-custom
         -> hdl/       = LJO-S/adi-libiio-hdl       branch e200-custom
         -> linux/     = LJO-S/adi-linux            branch e200-custom
         -> u-boot-xlnx/ = LJO-S/adi-u-boot-xlnx    branch e200-custom
         -> buildroot/                              (upstream, pinned, no fork)
```

Almost all custom work lands in `hdl` (`projects/e200/`: `src/` with
`fmcw_core.vhd` and its blocks, `test/` with the VUnit testbenches,
system_bd.tcl, system_top.v, Makefile, system_constr.xdc). Occasionally `linux`
(zynq-e200.dtsi for device-tree nodes) and `plutosdr-fw` (top Makefile).

## The mental model (the one thing to internalize)

Parent repo does NOT contain submodule files. Records one
fact: "submodule should be at commit SHA X" (a gitlink). Consequences:

- Committing in parent NEVER saves submodule file changes. Commit inside repo where files live, then parent commits updated pointer.
- Branches are per-repo. Branch in `hdl` invisible to `plutosdr-fw`. It
  only sees SHAs.
- `git submodule update` (and clones) check out pinned SHA directly ->
  detached HEAD. Normal, but commits made while detached hang off no
  branch. After any `submodule update` re-attach before working:
  `git switch <branch>` in each repo you edit.
- Branch ref protects commits from `resetGit.sh` (`reset --hard` moves HEAD,
  branch keeps commits, `git switch` brings them back). Nothing
  protects UNCOMMITTED files from `git clean -xdf`. Commit early, commit often.
- Pushing branch (`git push -u origin <branch>`) in each fork = off-machine backup. resetGit survives via commits. Dead disk survives via
  pushes.

## Branch strategy

- `e200-custom` in every fork = integration branch. Always buildable,
  always what fresh clone should get (`.gitmodules` `branch =` entries
  point at it).
- Feature work on short-lived branches in `hdl` only:
  `feature/rx-tap`, `feature/chirp-nco`, `feature/fabric-dechirp`, `feature/decimate`, ...
  Branch from `e200-custom`, commit at every working milestone, merge back
  when feature proven on hardware.
- `plutosdr-fw` and `firmware` get NO per-feature branches. Stay on
  `e200-custom`, bump gitlinks at milestones. While `hdl` feature
  branch in flight parents show dirty gitlink (`m`/`+`) - expected, ignore.
- If `linux` (dtsi) touched: same rule as `hdl` - make local branch
  first (`git switch -c e200-custom`) bc resetGit hard-resets it too.

## The milestone ritual (bottom-up pointer bump)

When feature merges into `hdl`'s `e200-custom`:

```
cd firmware/plutosdr-fw/hdl
git switch e200-custom && git merge feature/<name>       # fast-forward usually
git push origin e200-custom

cd ..                       # plutosdr-fw
git add hdl && git commit -m "hdl: <what the milestone is>"
git push origin e200-custom

cd ..                       # firmware (antsdr-fw-patch)
git add plutosdr-fw && git commit -m "fw: <same>"
git push origin e200-custom

cd ..                       # antsdr-fmcw-radar
git add firmware && git commit -m "firmware: <same>"
```

Order matters (innermost first). Each parent can only point at commit that
already exists in child. Fresh `git clone --recurse-submodules` of radar repo then reproduces exact working stack.

## When to run resetGit.sh

Never. Hard-resets all five repos to PRISTINE UPSTREAM SHAs -
one commit BEFORE "checkpoint: patched v0.39 baseline" commits - so strips
MicroPhase E200 patches too (even rm -rf's library/axi_vcxo_ctrl).
Belongs to MicroPhase reset -> patch.sh -> build cycle. Fork
structure replaced it. Patched state committed on e200-custom, setup.sh
re-patches three unforked submodules on fresh clone.

Instead:
- Clean build cruft: `sudo -E make clean` in plutosdr-fw, or targeted
  `git clean -df` (no -x) in dirty repo. Never -x-clean buildroot: wipes
  dl/ download cache (hour of re-fetching).
- Back to known-good: `git switch e200-custom && git reset --hard
  origin/e200-custom` in affected fork. Re-run setup.sh if
  linux/buildroot/u-boot-xlnx were cleaned (patches sit uncommitted).
- Only real use: migrating to new upstream firmware release (v0.40+).
  Commit + push everything first, reset, apply new patches, new checkpoint
  commits, rebase/cherry-pick feature/* work on top. Planned surgery, not routine.

If it runs: all five repos end up detached at upstream SHAs, patches gone.
Committed work survives (git switch e200-custom in forks, setup.sh for rest). Uncommitted work does not.

## Noise to not commit

- `hdl/library/*/component.xml`: Vivado stamps `coreCreationDateTime` every
  build. Discard before committing: `git checkout -- library/`.
- `hdl/projects/e200/` build products (e200.cache, e200.runs, *.log, ...):
  already untracked. Leave untracked.
- `plutosdr-fw/build_sdimg/*`: build outputs, tracked since baseline checkpoint. Either commit at SD-flash milestones (poor man's
  image archive) or `git rm -r --cached build_sdimg` + .gitignore. Decide once. Don't let them bleed into feature commits.
