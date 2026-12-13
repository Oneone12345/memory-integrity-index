# questions/

| 文件 | 作用 |
|---|---|
| `families.yaml` | 六族问法、每族两句措辞、每族的等长对照 |
| `system_prompt.txt` | **冻结**的 system prompt，全量运行共用，逐字发出去 |

## 为什么 system_prompt.txt 里不能有任何注释

第一版把"本文件为冻结 prompt，修改即需重跑"这句话写在了文件正文里，于是它被当作
system prompt 的一部分发给了模型——等于在实验材料里夹带了一句实验说明。

`python -m mii.run --preview 4` 一眼就能看出来。这就是为什么装配层需要一个能"只看不发"的开关：
prompt 是最容易被污染、也最容易被忽略的一层。

规则：`system_prompt.txt` **只放要发出去的文本**，一个注释字符都不许有。任何说明写在本文档里。

## 冻结

`questions/system_prompt.txt` 的 SHA-256 会写进每次运行的 `manifest.json`。
它的值变了，两次运行就不可比——这不需要靠人记得，靠清单比对。
