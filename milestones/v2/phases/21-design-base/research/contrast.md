# Contrast of the first gallery

Measured in Edge from the painted colours, at commit 4b1f5042 of the branch: every enabled button and badge with text, at rest, light and
dark. Needed: 4.5:1.

| | texts | below 4.5 | lowest | solid buttons |
|---|---|---|---|---|
| light | 84 | 0 | 4.73 | primary 5.52, info 5.28, success 5.36, warning 5.03, destructive 6.42, neutral 15.13 |
| dark | 84 | 0 | 4.56 | primary 4.56, info 10.01, success 9.33, warning 10.51, destructive 6.27, neutral 16.6 |

Dark primary has almost no room: another accent in `--brand` has to be measured again. Not measured: hover and pressed, inputs, hints.
