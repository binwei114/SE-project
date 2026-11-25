// 【仅前端使用的纯测试数据】本文件中的 mentors 数组只服务于 src/api/mockChat.ts 的
// 离线对话兜底（显式设置 VITE_CHAT_MOCK=true 时启用），页面展示数据一律以后端
// GET /api/mentors 为准。其内容与后端 demo/backend/app/data/seed_data.py 重复，
// 修改时需两边手动同步。colleges / directions / directionGroups 为浏览页导航分类。
// 单位名称参考北京大学官方院系列表；人物及归属均为虚构 UI 示例。
export const colleges = [
  { id: 'computer', name: '计算机学院' },
  { id: 'intelligence', name: '智能学院' },
  { id: 'electronics', name: '电子学院' },
  { id: 'circuits', name: '集成电路学院' },
  { id: 'software', name: '软件与微电子学院' },
  { id: 'math', name: '数学科学学院' },
  { id: 'future', name: '未来技术学院' },
  { id: 'interdisciplinary', name: '前沿交叉学科研究院' },
]

export function collegeName(id: string) {
  return colleges.find(college => college.id === id)?.name ?? id
}

export interface Mentor {
  id: string
  name: string
  title: string
  collegeId: string
  tags: string[]
  intro: string
  topics: string[]
  papers: { title: string; year: number }[]
}

export const mentors: Mentor[] = [
  { id: 'wen-yu', name: '温予', title: '副教授', collegeId: 'future', tags: ['医学成像', '生物医学人工智能'],
    intro: '研究医学影像的计算分析方法，探索机器学习在生物医学数据理解中的应用。', topics: ['医学影像的表示学习'], papers: [{ title: '医学影像的联合表示方法（示例）', year: 2026 }] },
  { id: 'ye-heng', name: '叶衡', title: '助理教授', collegeId: 'electronics', tags: ['信号处理', '通信系统'],
    intro: '研究通信系统中的信号处理方法，关注复杂环境下的信息传输与感知。', topics: ['无线信号的联合感知'], papers: [{ title: '无线信号的鲁棒估计（示例）', year: 2025 }] },
  { id: 'song-yan', name: '宋研', title: '副教授', collegeId: 'circuits', tags: ['集成电路', '低功耗设计'],
    intro: '研究集成电路设计，关注计算与传感任务中的低功耗实现。', topics: ['低功耗计算电路'], papers: [{ title: '低功耗计算单元设计（示例）', year: 2026 }] },
  { id: 'gu-an', name: '顾安', title: '教授', collegeId: 'software', tags: ['软件工程', '程序分析'],
    intro: '研究软件开发与分析方法，关注软件系统的可靠性与维护。', topics: ['自动化程序分析'], papers: [{ title: '面向软件维护的程序分析（示例）', year: 2025 }] },
  { id: 'lu-xing', name: '陆行', title: '助理教授', collegeId: 'intelligence', tags: ['具身智能', '机器人学习', '强化学习'],
    intro: '研究智能体与物理环境的交互，探索机器人从视觉观察和操作经验中学习技能的方法，关注感知、决策与动作之间的联系。',
    topics: ['视觉与动作联合建模', '机器人操作技能的仿真到现实迁移'],
    papers: [{ title: '基于视觉反馈的机器人操作学习（示例）', year: 2026 }] },
  { id: 'lin-zhiyuan', name: '林知远', title: '教授', collegeId: 'computer', tags: ['机器学习', '高效训练', '分布式计算'],
    intro: '围绕机器学习模型的训练与部署开展研究，关注算法效率与计算系统之间的联系，探索适用于大规模数据的学习方法。',
    topics: ['面向资源受限场景的模型压缩方法', '分布式学习中的计算与通信优化'],
    papers: [{ title: '面向分布式训练的自适应任务调度（示例）', year: 2026 }, { title: '低资源场景下的模型压缩方法（示例）', year: 2025 }] },
  { id: 'shen-yue', name: '沈悦', title: '副教授', collegeId: 'intelligence', tags: ['计算机视觉', '多模态学习', '表示学习'],
    intro: '研究视觉数据的表示与理解，关注图像、文本等多种信息之间的关联，以及少量标注条件下的模型学习。',
    topics: ['图像与文本的联合表示学习', '少样本视觉识别'], papers: [{ title: '少样本条件下的跨模态表示学习（示例）', year: 2026 }] },
  { id: 'zhou-jing', name: '周景', title: '教授', collegeId: 'computer', tags: ['自然语言处理', '信息检索', '知识增强'],
    intro: '研究文本理解与信息检索，关注如何从文档中定位相关知识，并在语言模型应用中提供可追溯的信息依据。',
    topics: ['检索增强生成的证据组织', '长文档语义检索'], papers: [{ title: '长文档检索中的证据定位（示例）', year: 2025 }] },
  { id: 'xu-qing', name: '许清', title: '副教授', collegeId: 'computer', tags: ['数据库', '存储系统', '查询优化'],
    intro: '研究数据管理与存储系统，关注复杂查询的执行效率，以及数据访问模式与底层存储结构之间的关系。',
    topics: ['混合负载下的查询优化', '面向分析任务的存储布局'], papers: [{ title: '混合负载下的自适应查询执行（示例）', year: 2026 }] },
  { id: 'chen-mo', name: '陈墨', title: '教授', collegeId: 'math', tags: ['算法设计', '复杂性', '密码学'],
    intro: '研究算法设计与计算问题的理论边界，关注组合优化问题，以及安全计算中的算法与复杂性分析。',
    topics: ['组合优化的近似算法', '隐私计算中的算法分析'], papers: [{ title: '约束组合优化的近似方法（示例）', year: 2025 }] },
  { id: 'jiang-ning', name: '江宁', title: '助理教授', collegeId: 'interdisciplinary', tags: ['人机交互', '可视化', '交互设计'],
    intro: '研究人如何借助交互工具理解复杂信息，关注数据可视化与交互系统的设计和实验评估。',
    topics: ['科研文献的交互可视化', '探索式数据分析工具'], papers: [{ title: '面向文献探索的交互可视化工具（示例）', year: 2026 }] },
  { id: 'qin-lang', name: '秦朗', title: '教授', collegeId: 'computer', tags: ['体系结构', '硬件加速', '存算一体'],
    intro: '研究面向大模型推理的硬件加速结构，关注计算与存储之间的数据搬移开销，欢迎修过计算机组成原理、对硬件设计有兴趣的学生联系。',
    topics: ['面向大模型推理的存算一体加速器结构', '近存计算中的数据流调度优化'],
    papers: [{ title: '面向大模型推理的存算一体加速结构（示例）', year: 2026 }, { title: '近存计算的数据流调度优化（示例）', year: 2025 }] },
  { id: 'ji-yuan', name: '季远', title: '副教授', collegeId: 'computer', tags: ['体系结构', '并行计算'],
    intro: '研究多核与众核处理器的体系结构，关注缓存一致性与片上互连的性能瓶颈。',
    topics: ['多核处理器的缓存一致性协议', '片上网络的拥塞控制'], papers: [{ title: '众核处理器缓存一致性协议研究（示例）', year: 2025 }] },
]

// 二级领域沿用 Berkeley EECS；五个导航组为本项目归并，每个领域只出现一次。
export const directions = [
  { id: 'ai', name: '人工智能', mentorIds: ['lin-zhiyuan', 'shen-yue', 'zhou-jing', 'lu-xing'] },
  { id: 'robotics', name: '控制、智能系统与机器人', mentorIds: ['lu-xing'] },
  { id: 'graphics', name: '计算机图形学', mentorIds: ['jiang-ning'] },
  { id: 'hci', name: '人机交互', mentorIds: ['jiang-ning'] },
  { id: 'architecture', name: '计算机体系结构与工程', mentorIds: ['qin-lang', 'ji-yuan'] },
  { id: 'cps', name: '信息物理系统与设计自动化', mentorIds: [] },
  { id: 'databases', name: '数据库管理系统', mentorIds: ['xu-qing'] },
  { id: 'systems', name: '操作系统与网络', mentorIds: ['lin-zhiyuan', 'xu-qing'] },
  { id: 'software', name: '程序设计系统', mentorIds: ['gu-an'] },
  { id: 'security', name: '安全', mentorIds: ['chen-mo'] },
  { id: 'theory', name: '理论', mentorIds: ['chen-mo'] },
  { id: 'information', name: '信息、数据、网络与通信科学', mentorIds: ['zhou-jing', 'ye-heng'] },
  { id: 'signals', name: '信号处理', mentorIds: ['ye-heng'] },
  { id: 'energy', name: '电力与能源', mentorIds: [] },
  { id: 'circuits', name: '集成电路', mentorIds: ['song-yan'] },
  { id: 'mems', name: '微纳机电系统', mentorIds: [] },
  { id: 'electronics', name: '物理电子学', mentorIds: [] },
  { id: 'bio', name: '生物系统与计算生物学', mentorIds: ['wen-yu'] },
  { id: 'education', name: '教育', mentorIds: [] },
  { id: 'scientific', name: '科学计算', mentorIds: [] },
]

export const directionGroups = [
  { id: 'intelligent', name: '智能与交互', directionIds: ['ai', 'robotics', 'graphics', 'hci'] },
  { id: 'systems', name: '系统与软件', directionIds: ['architecture', 'cps', 'databases', 'systems', 'software', 'security'] },
  { id: 'theory', name: '理论与信息', directionIds: ['theory', 'information', 'signals'] },
  { id: 'electronics', name: '电子与器件', directionIds: ['energy', 'circuits', 'mems', 'electronics'] },
  { id: 'applications', name: '交叉与应用', directionIds: ['bio', 'education', 'scientific'] },
]
