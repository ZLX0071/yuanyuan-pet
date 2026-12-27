# 杏仁柯基 2.5D · 2.0.2 RC2

使用 Blender 4.5 LTS 独立建模，预渲染到 484 × 380 的透明帧，沿用主应用的姿态、感知、互动与衣橱。外形参考 [Purina](https://www.purina.lv/atrodi-majdzivnieku/sunu-skirnes/velsas-korgijs-pembroks) 和 [ZOO](https://www.zoo.no/dyrefakta/hunderaser/welsh-corgi-pembroke) 的彭布罗克柯基照片。未包含外部图片。源代码和本目录生成的柯基素材按仓库 MIT 条款提供，原个人形象授权范围不变。

在干净工作树的根目录执行 python scripts/prepare_community.py 新目录，再进入新目录执行 python scripts/verify_mac.py。Windows 在仓库根目录执行 python scripts/build_windows.py 会自动准备相同的社区版。请不要把个人版目录打包外发。

以下为建模维护命令，在本目录的独立副本运行。设置 ATLAS 为新空目录，避免复用旧帧。修改造型后重新检查口鼻锚点、落脚、帽檐与叼球位置。

```sh
STUDIO=1 MASTER=1 SIZE=1280 SPP=24 blender -b --factory-startup --python-exit-code 1 -P corgi.py
blender -b Studio.blend --python-exit-code 1 -P check.py
ATLAS=renders SPP=6 blender -b --factory-startup --python-exit-code 1 -P atlas.py
```

将核准后的 renders 内容放入 packaging/community/almond/sprites。发布输入固定为 18 个状态、82 帧。实际应用由 Qt 进行逐帧渲染与动态合成，无需安装 Blender。
