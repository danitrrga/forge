# The secrets scan of pre-push (a push to the docs branch), of ci-local and of .github/workflows/ci.yml. Each sources this file in a subshell,
# inside the repository and without `set -e`, puts the rules it trusts in $rules and calls `scan`. A check that cannot run ends that subshell
# with 1.
dir=$(git rev-parse --absolute-git-dir) || exit 1
# For every git from here on, gitleaks' own too: this repository, the commits themselves and not what a replace ref shows for them, and the
# patch of a root commit, which a setting of the person's can leave out.
unset $(git rev-parse --local-env-vars)
export GIT_DIR="$dir" GIT_NO_REPLACE_OBJECTS=1 GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=log.showRoot GIT_CONFIG_VALUE_0=true
rules=$(mktemp -d) || exit 1
trap 'cd / && rm -rf "$rules"' EXIT
trap 'exit 130' HUP INT TERM

# scan WHO REVISION...: gitleaks over the commits `git log REVISION...` lists, twice; WHO begins each refusal. From the repository, for the rules
# tied to a file type; there it skips other files by name (a .pdf, a lockfile) and reads no message and no file name. So also from their
# patch as text, where there are no files. The rules are gitleaks' own when $rules has no .gitleaks.toml.
scan() {
    who=$1
    shift
    # Neither colors nor a converter of the person's change the patch. One space between words: gitleaks hands two to git as an empty word.
    opts=$(echo --no-color --no-textconv --no-ext-diff --text --remerge-diff "$@")
    # git shows nothing of what a merge of more than two branches adds itself.
    many=$(git rev-list --min-parents=3 --max-count=1 "$@") || exit 1
    if [ -n "$many" ]; then
        echo "$who: refused: commit $many merges more than two branches at once, which the secrets scan cannot read: merge them one at a time" >&2
        exit 1
    fi
    # From this folder, neither gitleaks nor mise finds a settings file of the scanned repository.
    cd "$rules" || exit 1
    [ -f .gitleaks.toml ] || printf '[extend]\nuseDefault = true\n' >.gitleaks.toml || exit 1
    set -- mise x gitleaks@8.30.1 -- gitleaks
    "$@" version </dev/null >/dev/null 2>&1 || set -- gitleaks
    if ! "$@" version </dev/null >/dev/null 2>&1; then
        echo "$who: refused: neither mise nor a gitleaks on PATH starts gitleaks, so the secrets scan cannot run: install gitleaks 8.30.1 (or mise, which fetches it) and try again" >&2
        exit 1
    fi
    if ! git log -p -U0 --format=fuller --encoding=UTF-8 --no-decorate $opts >patch; then
        echo "$who: refused: git could not show every commit, so the secrets scan cannot read them" >&2
        exit 1
    fi
    # Without NUL bytes, so that text in UTF-16 is read too. On its own and not in a pipe, which would lose its exit code.
    if ! LC_ALL=C tr -d '\000' <patch >plain; then
        echo "$who: refused: could not take the NUL bytes out of the commits, so the secrets scan cannot read them" >&2
        exit 1
    fi
    # Without what the commits take out (it is there already, or in the commit that added it), and with a blank line after each line:
    # gitleaks reads in pieces that end at a blank line, and with none in reach it cuts anywhere, a token too. The blanks in front keep the
    # text out of the first bytes, by which gitleaks takes a text for a binary file and skips it.
    { printf '%36870s' '' && LC_ALL=C sed -e 's/^[-@].*//' -e 's/^+//' -e G plain; } >text || exit 1
    flags="--redact --verbose --no-banner --no-color --ignore-gitleaks-allow --config .gitleaks.toml --gitleaks-ignore-path ."
    [ ! -f gitleaks-baseline.json ] || flags="$flags --baseline-path gitleaks-baseline.json"
    found=
    "$@" git $flags --log-opts="$opts" "$dir" </dev/null >scan.log 2>&1 || found=1
    # gitleaks prints an error of its git as "[git] ..." and exits 0.
    grep -qF '[git] ' scan.log
    [ $? -eq 1 ] || { found=1; echo "git failed inside gitleaks, or its output could not be searched" >>scan.log; }
    "$@" stdin $flags --report-format json --report-path report.json <text >text.log 2>&1 || found=1
    # It exits 0 on a text it took for a binary file, having "scanned ~0 bytes".
    grep -q 'scanned ~[1-9]' text.log || found=1
    [ -n "$found" ] || return 0
    cat scan.log text.log >&2
    # Line N of the text is line (N + 1) / 2 of the patch, and the commit is the last one named up to there.
    [ ! -f report.json ] || sed -n 's/^ *"StartLine": *\([0-9]*\).*/\1/p' report.json | while read -r n; do
        LC_ALL=C sed -n "1,$(((n + 1) / 2))s/^commit /in commit /p" patch | tail -n 1
    done | uniq >&2
    echo "$who: refused: gitleaks found a secret or did not finish (above). A secret stays in the commit that added it: rewrite that commit, a later one does not take it out" >&2
    exit 1
}
