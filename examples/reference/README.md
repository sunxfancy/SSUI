# 用一张图片体验三类 SSUI 工作流

这三个脚本只用 CPU，不下载模型。输入一张主体居中的方形 PNG 或 JPEG，分别观察像素变换、逐帧动画和网格着色。

1. 在已安装依赖的仓库根目录，分别在两个终端运行 `yarn dev:server` 和 `yarn dev:executor`。
2. 在 SSUI 中打开本目录下的一个工作流脚本，选择 `generate`，在 ImageUploader 中上传图片，点击「运行 generate」。
3. 在结果区查看输出。项目的 `output/` 目录也会保留生成文件。换一张主色不同的图片重新运行，观察三个结果的变化。

| 入口 | 返回类型 | 可验证的效果 |
| --- | --- | --- |
| [workflow-image.py](workflow-image.py) | Image | 原尺寸 RGB 反色 PNG，输入 #123456 变成 #EDCBA9 |
| [workflow-video.py](workflow-video.py) | Video | 将中心裁剪的图片装入白边卡片，在深蓝色背景上左右往返。MP4 为 256×144，12 fps，共 24 帧 |
| [workflow-3d.py](workflow-3d.py) | Mesh | 以整张图片的平均色为单位立方体着色。GLB 有 12 个三角面，支持在兼容查看器中旋转 |

视频编码依赖 imageio 和支持 libx264 的 FFmpeg，3D 示例使用 trimesh。三维示例演示几何体构建与导出，无需 AI 重建模型。不同编码器可能造成视频像素细微变化。

## 共享和验证

三个入口共享 [reference_media.py](reference_media.py) 和 ssproject.yaml。迁移时复制整个源码目录并重新上传输入图片。如果使用[单脚本工作流交换](../../doc/WorkflowBundle.md)，需另外审阅并复制 reference_media.py 到导入目录，并更新 parameters.json 中的输入文件路径。该辅助模块是普通 Python 代码，运行前应一并检查其来源与内容。

在仓库根目录运行 `yarn test_on reference_workflows_test`。测试通过 SSLoader 读取脚本并准备参数，使用合成图片生成三种文件，再重新解码以验证颜色、运动和网格结构。
