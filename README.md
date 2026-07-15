这个模块的目标是从嘈杂的单声道视频中，提取出目标说话人的纯净人声。

**ClearerVoice-Studio**

* **简介** ：由ModelScope（阿里达摩院）开源的AI语音处理工具包，集成了语音增强、分离、**目标说话人提取**等多种SOTA预训练模型。
* **集成优势** ：提供完整的训练和推理脚本，支持`pip install clearvoice`一键安装，并提供了灵活的NumPy数组接口，方便集成到你的Python流水线中。
* **使用方式** ：直接调用其预训练模型进行推理，无需从头训练。

这个模块的目标是从视频中推断出声学场景的3D几何结构，为空间音频渲染提供必要的声学先验（如房间脉冲响应RIR）。

**NeRAF (Neural Radiance and Acoustic Fields)**[](https://openi.pcl.ac.cn/yangb02/NeRAF_official)

* **简介** ：ICLR 2025论文，能够**联合学习**场景的辐射场（视觉）和声场（声学）[](https://openi.pcl.ac.cn/yangb02/NeRAF_official)。它可以合成新视角的视图和**新位置的空间化房间脉冲响应（RIR）** 。
* **集成优势** ：作为**Nerfstudio**的一个模块实现[](https://openi.pcl.ac.cn/yangb02/NeRAF_official)，继承了Nerfstudio强大的3D场景重建能力。提供了在RAF和SoundSpaces数据集上预训练的模型权重[](https://openi.pcl.ac.cn/yangb02/NeRAF_official)。
* **使用方式** ：你需要将输入视频处理成Nerfstudio支持的数据格式，然后加载预训练好的NeRAF模型进行推理，即可获得场景的RIR等声学信息。



这个模块的目标是将提取出的纯净人声和场景声学先验，合成为目标位置的一阶Ambisonics (FOA) 音频。

* **方案：ImmerseDiffusion**[](https://paperswithcode.com/paper/immersediffusion-a-generative-spatial-audio)
  * **简介** ：一个端到端的生成式空间音频模型，能以**空间、时间和环境条件**为输入，生成FOA格式的3D沉浸式声景[](https://paperswithcode.com/paper/immersediffusion-a-generative-spatial-audio)。
  * **集成优势** ：模型结构清晰，由 **空间音频编码器(Codec)** 、**条件控制模块**和**潜空间扩散模型**三部分组成。
  * **使用方式** ：将模块一提取的**纯净人声**作为音频源，将模块二得到的**场景RIR等先验**和**目标三维坐标**作为条件，输入到ImmerseDiffusion模型中进行推理，即可生成最终的FOA音频。

flowchart TD
    A[输入: 嘈杂单声道视频 + 目标人声参考] --> B[阶段一: 目标说话人提取]

    subgraph B [阶段一: 目标说话人提取]
        B1[ClearerVoice-Studio / Fast-TSE] --> B2[提取出的纯净目标人声（单声道WAV）]
    end

    B2 --> C[阶段二: 声学场景结构发现]
    B2 --> D[阶段三: 空间音频生成]

    subgraph C [阶段二: 声学场景结构发现]
        C1[NeRAF / SOAF] --> C2[场景几何与声学先验（如RIR, JSON）]
    end

    subgraph D [阶段三: 空间音频生成]
        D1[ImmerseDiffusion / DynFOA] --> D2[目标说话人位于三维空间特定位置的Ambisonics音频（FOA格式）]
    end

    C2 --> D1

    D2 --> E[输出: Ambisonics音频]
