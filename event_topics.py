"""Bilingual programme-level classification shared by all event sources."""
import re
import unicodedata

# Bump this when topic rules change so an outage cannot revive old labels.
TOPIC_VERSION = 4
# Short keys are shared with the topic picker. Others is exclusive.
TOPIC_PATTERNS = {
    "llms": re.compile(
        r"(?<![a-z])(?:llms?|nlp|gpts?|chatgpt|deepseek|qwen|rag|claude|gemini|llama)(?![a-z])|"
        r"language models?|natural language processing|retrieval[ -]augmented|language production|"
        r"prompt engineering|machine translation|speech recognition|chatbots?|"
        r"语言模型|語言模型|(?<!视觉)(?<!視覺)大模型|自然语[言音]|自然語[言音]|提示词|提示詞|文本生成|对话模型|聊天机器人|聊天機器人", re.I),
    "agents": re.compile(
        r"(?<![a-z])(?:agents?|agentic|multi[ -]?agent|mcp|copilot|codex|openclaw|workbuddy|"
        r"claude code|cursor|vibe[ -]?coding|ai coding|(?:ai|coding) assistants?|ai automation workflows?|tool[ -]use)(?![a-z])|"
        r"智能体|智能體|智能代理|智能助[手理]|AI\s*(?:助[手理]|编程|編程|(?:自[动動]化)?工作流|数字员工|數字員工)|自主代理|多代理", re.I),
    "vision": re.compile(
        r"computer vision|machine vision|visual (?:recognition|perception|generation|understanding)|"
        r"vision[ -]language|image (?:analysis|generation|recognition|segmentation|processing|synthesis)|"
        r"video (?:generation|synthesis|understanding)|medical imaging|object detection|3d (?:reconstruction|scene)|language and vision|video diffusion|image and graphics processing|"
        r"face recognition|biometrics|visual computing|\bvlms?\b|(?:ai|generative) (?:image|video|film|animation|animated)|"
        r"计算机视觉|電腦視覺|机器视觉|機器視覺|图像识别|图像生成|圖像生成|影像辨識|影像分析|医学影像|"
        r"目[标標][检檢][测測]|三维重建|文生图|文生视频|(?:AI|智能)\s*(?:视频|影片|影像|绘画|繪圖|漫剧|短剧|影视|动画)|视频生成|視覺模型", re.I),
    "embodied": re.compile(
        r"\b(?:robots?|robotics?|roboticists?|embodied (?:ai|intelligence|agents?)|humanoids?|"
        r"autonomous (?:driving|vehicles?|navigation)|physical (?:ai|intelligence)|drones?|VLA)\b|"
        r"(?<!聊天)机器人|(?<!聊天)機器人|机械臂|機械臂|具身(?:智能|智慧|AI)|自动驾驶|自動駕駛|无人机|無人機|人形機械人", re.I),
    "science": re.compile(
        r"ai[ -]?(?:4|for)[ -]?(?:science|scientific|biology|chemistry|medicine|health(?:care)?|pathology|materials|physics)|"
        r"scientific (?:ai|machine learning|discovery|computing)|bioai|ai (?:in|for) (?:biolog|drug|medical|genomic|health|protein|materials|life science)|"
        r"drug (?:discovery|design)|protein (?:folding|design|structure)|(?:medical|materials|biomedical|healthcare) ai|"
        r"virtual cells?|computational (?:biology|pathology)|brain network omics|materials discovery|molecular (?:model|design)|alphafold|"
        r"科学智能|科學智能|智能科学计算|AI\s*(?:制药|製藥|医[疗学]|醫[療學]|药物|藥物|生命科学|材料)|"
        r"(?:医疗|醫療|生命科学|生物医药|生物醫藥|医学|醫學|材料)\s*(?:AI|人工智能)|蛋白质|蛋白質|药物发现|虚拟细胞|虛擬細胞", re.I),
    "ml": re.compile(
        r"\b(?:ai research|ml research|learning theory|foundation models?|model training|stochastic gradient descent|SGD|machine learning|reinforcement learning|"
        r"deep learning|interpretability|neural networks?|world models?|diffusion models?|generative model(?:s|l?ing)|"
        r"statistical learning|self[ -]supervised|graph learning|model evaluation|operations research|"
        r"optimization(?:,| and) statistics|probabilistic model(?:ling|s)|ML|GNNs?)\b|"
        r"机器学习|機器學習|强化学习|強化學習|神经网络|神經網絡|深度学习|深度學習|世界模型|模型评测|随机梯度|擴散模型|扩散模型|人工智[能慧]研究", re.I),
    # In a headline these terms indicate a primary theme. In prose they can
    # just be a tool, an exhibitor or a single pitch in a longer programme.
    "chips": re.compile(
        r"\b(?:microchips?|chip(?:set|let)?s?|semiconductors?|gpus?|npus?|tpus?|asics?|"
        r"ai accelerators?|microcontrollers?|integrated circuits?|silicon photonics|"
        r"data[ -]?cent(?:er|re)s?|server farms?|processor architecture)\b|"
        r"芯片|晶片|晶圆|晶圓|半导体|半導體|集成电路|積體電路|数据中心|數據中心|資料中心|"
        r"算力中心|智算中心|处理器架构|處理器架構", re.I),
}

# Descriptions need a specific technical topic or a dedicated session.
CHIP_PROGRAMME = re.compile(
    r"\b(?:chip(?:let)?|semiconductor|processor|asic|gpu|npu|tpu|accelerator|integrated circuit)[ -]"
    r"(?:design|architecture|fabrication|packaging|manufacturing|lithography|verification|programming|clusters?)\b|"
    r"\bdata[ -]?cent(?:er|re)(?:s? (?:cooling|power|infrastructure|operations|networking|construction|design|efficiency)|"
    r" liquid cooling)\b|"
    r"\b(?:track|workshop|session|tutorial|focus(?:es|ed)?) (?:on|dedicated to) (?:ai |the )?"
    r"(?:chips?|semiconductors?|data[ -]?cent(?:er|re)s?|gpus?|asics?)\b|"
    r"(?:芯片|晶片|半导体|半導體|处理器|處理器|GPU|NPU|ASIC)(?:设计|設計|架构|架構|制造|製造|封装|封裝|集群|叢集)|"
    r"(?:数据中心|數據中心|資料中心|智算中心)(?:液冷|散热|散熱|建设|建設|供电|供電|运维|運維)|"
    r"(?:聚焦|专场|專場|专题|專題)(?:AI|人工智能)?(?:芯片|晶片|半导体|半導體|数据中心|數據中心|資料中心)", re.I)

# Reviewed programmes whose tracks are not apparent from their headlines.
REVIEWED = {
    "9i4xml": ["embodied", "science", "ml"],
    "3mop0d": ["science"],
    "4y01fl": ["chips"],
    "cqz78z": ["embodied", "chips"],
    "3mvk09": ["embodied", "ml"],
    "29rr74": ["ml"],
    "cg4mhl": ["agents", "embodied"],
    "99nmyy": ["embodied", "ml"],
    "1whaq6": ["embodied"],
    "r0ptmf": ["embodied"],
    "7ei1xj": ["embodied"],
}


def topics_for(item, feed=""):
    if item.get("ref") in REVIEWED:
        return REVIEWED[item["ref"]]
    supplied = item.get("topics")
    if isinstance(supplied, list) and supplied and all(k in (*TOPIC_PATTERNS, "other") for k in supplied):
        return [k for k in TOPIC_PATTERNS if k in supplied] or ["other"]
    names = " ".join(str(item.get(k) or "") for k in ("title", "titleZh"))
    description = " ".join(str(item.get(k) or "") for k in ("summary", "agenda")).strip()
    content = unicodedata.normalize("NFKC", names + " " + description)
    matched = {key for key, pattern in TOPIC_PATTERNS.items()
               if key != "chips" and pattern.search(content)}
    # Some feeds supply just a short subject list instead of prose.
    chip = TOPIC_PATTERNS["chips"]
    subjects = re.split(r"\s*(?:与|與|和|及|&|\band\b)\s*", description, flags=re.I)
    brief = len(description) <= 45 and len(subjects) <= 2 and not re.search(r"[,，。;；:：、.]", description)
    if chip.search(names) or CHIP_PROGRAMME.search(description) or (brief and any(chip.fullmatch(s) for s in subjects)):
        matched.add("chips")
    return [k for k in TOPIC_PATTERNS if k in matched] or ["other"]
