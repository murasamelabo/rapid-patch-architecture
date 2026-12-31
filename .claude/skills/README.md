# スキルの写し

日本語を書くためのスキルの写しを置く。正本は [murasamelabo/japanese-writing-skills](https://github.com/murasamelabo/japanese-writing-skills) にある。

| スキル | 写した版 |
|---|---|
| `japanese-context-writing` | `aa6043da64d318a38fb4dfdaa87730ab0572f7b9`（2026-12-29） |
| `tech-writing-ja` | 同上 |

ここにある写しは直接直さない。直すときは正本を直し、次の手順で写し直す。

1. 正本をクローンする。

   ```bash
   git clone --depth 1 https://github.com/murasamelabo/japanese-writing-skills <正本のフォルダー>
   ```

2. このリポジトリの根で、古い写しを消してから写す。

   ```bash
   rm -rf .claude/skills/japanese-context-writing .claude/skills/tech-writing-ja && cp -r <正本のフォルダー>/.github/skills/. .claude/skills/
   ```

3. 上の表の版を、写したコミットに書き換える。
