import { ref } from 'vue'
import { FULL_EN_DICT } from './i18n-dict'

export type Locale = 'zh' | 'en'

const STORAGE_KEY = 'molu-locale'

function readInitialLocale(): Locale {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (saved === 'en' || saved === 'zh') return saved
  } catch {}
  return 'zh'
}

export const locale = ref<Locale>(readInitialLocale())

export function t(zh: string, en: string): string {
  return locale.value === 'en' ? en : zh
}

// High-precision domain dictionary covering all 32 components in MoLv (Contract AI Risk Hub)
const EXACT_MAP: Record<string, string> = {
  // Brand & Topbar
  '墨律': 'MoLv',
  '智能合同风控中枢': 'Contract AI Risk Hub',
  '退出登录': 'Sign Out',
  '登录页': 'Sign In',
  '当前角色': 'Role',
  '快捷指令面板 (Ctrl+K)': 'Command Palette (Ctrl+K)',
  '快捷搜索': 'Quick Search',
  '合同管理': 'Contract Hub',
  '正在读取工作区…': 'Loading workspace…',

  // Roles (concise for single-line topbar)
  '业务经办人': 'Owner',
  '经办人': 'Owner',
  '法务审查': 'Legal',
  '法务审查员': 'Legal',
  '法务': 'Legal',
  '合同审批': 'Approver',
  '合同审批人': 'Approver',
  '审批人': 'Approver',
  '履约负责人': 'Fulfillment',
  '履约': 'Fulfillment',

  // Role Desk Titles & Navigation
  '经办人工作台': 'Owner Workspace',
  '法务工作台': 'Legal Workspace',
  '审批人工作台': 'Approval Workspace',
  '履约负责人工作台': 'Fulfillment Workspace',
  '履约工作台': 'Fulfillment Desk',
  '我的合同办理': 'My Contracts',
  '法务审查队列': 'Legal Review Queue',
  '待决策合同': 'Pending Decisions',
  '签后执行队列': 'Post-Sign Obligations',
  'AI 合同起草': 'AI Drafting',
  '合同起草': 'AI Drafting',
  '新建合同': 'New Contract',
  '审批进度': 'Track Status',
  '查看审批进度': 'Track Status',
  '我的合同': 'My Contracts',
  '签署登记': 'E-Signing',
  '合同问答': 'AI Assistant',
  'AI 问答': 'AI Assistant',
  '模型配置': 'Model Settings',
  'AI 配置': 'AI Setup',
  '审查待办': 'Review Queue',
  '待审查': 'Review Queue',
  '待我审查': 'Review Queue',
  '公司制度库': 'Policy Library',
  '制度库': 'Policy Library',
  '法律条款库': 'Policy Library',
  '复盘与风控': 'Risk Analytics',
  '复盘风控': 'Risk Analytics',
  '合同台账': 'Contract Ledger',
  '待我审批': 'Pending Approval',
  '待审批': 'Pending Approval',
  '审批与签署记录': 'Decision History',
  '审批台账': 'Approval Ledger',
  '审批记录': 'Decision Records',
  '审批记录详情': 'Approval Record',
  '履约任务台账': 'Obligation Tracker',
  '履约台账': 'Obligation Tracker',
  '合同归档库': 'Contract Archive',
  '履约档案': 'Archived Contract',
  '履约办理': 'Fulfillment Case',
  '合同详情': 'Contract Detail',

  // Lifecycle & Task Statuses
  '草拟中': 'Drafting',
  '待修订': 'Needs Revision',
  '待法务审查': 'In Legal Review',
  '待登记签署': 'Ready to Sign',
  '待签署': 'Pending Sign',
  '履约中': 'Fulfilling',
  '已归档': 'Archived',
  '已作废': 'Voided',
  '待确认': 'To Confirm',
  '条件未满足': 'Blocked',
  '待办理': 'Action Needed',
  '已逾期': 'Overdue',
  '已完成': 'Completed',
  '待法务确认': 'Awaiting Legal',
  '待经办人采纳': 'Ready to Apply',
  '已采纳': 'Adopted',
  '已驳回': 'Rejected',
  '版本已失效': 'Stale Version',
  '执行失败': 'Failed',
  '已入队': 'Queued',
  '处理中': 'Processing',
  '待人工查看': 'Ready for Review',
  '未完成': 'Incomplete',
  '已结束当前阶段': 'Stage Closed',
  '已退回': 'Returned',
  '待复核': 'Pending Review',
  '已批准': 'Approved',
  '已签署': 'Signed',
  '已解决': 'Resolved',
  '部分解决': 'Partially Resolved',
  '仍待处理': 'Still Open',
  '未改动': 'Unchanged',
  '新增': 'Added',
  '删除': 'Removed',
  '修改': 'Modified',
  '待核实': 'To Verify',
  '待填写': 'To Fill',
  '待补充': 'Missing',
  '在线': 'Online',
  '未配置': 'Unconfigured',
  '配置': 'Configure',

  // Login Portal
  '欢迎回来': 'Welcome Back',
  '快速体验 · 选择角色进入': 'Quick Demo · Select Role',
  '账号登录': 'Account Sign In',
  '初始化企业工作区': 'Initialize Workspace',
  '记住上次选择的角色': 'Remember last role',
  '进入工作台': 'Enter Workspace',
  '登录': 'Sign In',
  '用户名': 'Username',
  '账号': 'Account',
  '密码': 'Password',
  '显示': 'Show',
  '隐藏': 'Hide',
  '起草与签署': 'Draft & Sign',
  '风控与复盘': 'Risk & Retro',
  '摘要与签批': 'Brief & Approve',
  '义务与归档': 'Track & Archive',
  '点击或按 Esc 跳过开场': 'Click or press Esc to skip',

  // Drafting & Intake
  '一句话描述起草': 'Describe to Draft',
  '描述需求起草': 'Describe to Draft',
  '上传已有合同': 'Upload Contract',
  '上传合同原件': 'Upload Contract',
  '开始生成草案': 'Generate Draft',
  '生成草案': 'Generate Draft',
  '重新起草': 'Draft Again',
  '← 重新起草': '← Draft Again',
  '创建合同': 'Create Contract',
  '保存并送审': 'Save & Submit',
  '提交送审': 'Submit for Review',
  '撤回送审': 'Withdraw Submission',
  '我方立场': 'Our Position',
  '领域技能': 'Domain Skill',
  '自动识别': 'Auto-Route',
  '自动': 'Auto',
  '手动': 'Manual',
  '技能红线已生效': 'Active Skill Redlines',
  '本轮起草需求': 'Drafting Brief',
  '起草引用的附件': 'Cited Attachments',
  '展开查看': 'Expand',
  '收起': 'Collapse',
  '添加附件': 'Add Attachment',
  '局部润色': 'Refine Clause',
  '采纳建议': 'Apply Suggestion',
  '采纳整版修订': 'Apply Full Revision',
  '采纳修订': 'Apply Revision',
  '驳回建议': 'Dismiss',
  '保留原文': 'Keep Original',
  '手动接管改写': 'Manual Edit',
  '生成修订草稿': 'Generate Revision',
  '补业务信息': 'Fill Business Facts',
  '商业确认': 'Commercial Confirm',
  '合规衔接': 'Compliance Align',

  // External Compare
  '外部比对': 'Counterparty Diff',
  '防暗改比对': 'Anti-Tamper Diff',
  '相对方回传比对': 'Counterparty Diff',
  '仅看变动项': 'Changes Only',
  '导入为新版本': 'Import as New Version',
  '开始比对': 'Run Diff',

  // Legal Review & Approval
  '合同审查与修改': 'Revisions',
  '待审合同': 'To Review',
  '待确认依据': 'Clarify',
  '待确认口径': 'Clarify',
  '合同通用审查指引': 'General Contract Review Guide',
  '采购与结算指引': 'Procurement & Settlement Guide',
  '技术服务交付指引': 'Tech Service Delivery Guide',
  '软件许可管理指引': 'Software Licensing Guide',
  '数据与成果管理指引': 'Data & Deliverables Guide',
  '法务复核': 'Legal Review',
  '法务复核通过': 'Legal Approved',
  '法务复核结论': 'Legal Conclusion',
  '法务人工复核': 'Manual Legal Review',
  '法务退回': 'Legal Returned',
  '法务退回修订': 'Returned by Legal',
  '退回修订': 'Return for Revision',
  '退回原因': 'Return Reason',
  '退回意见': 'Return Notes',
  '审批通过': 'Approved',
  '审批退回': 'Rejected',
  '审批要点': 'Approval Summary',
  '审批摘要': 'AI Executive Brief',
  '审批决定': 'Approval Decision',
  '审批材料': 'Approval Package',
  '原文与附件': 'Full Contract & Exhibits',
  '合同正文': 'Contract Body',
  '合同附件': 'Exhibits',
  '合同前文': 'Preamble',
  '正文': 'Body',
  '附件': 'Exhibits',
  '原文': 'Original',
  '条款': 'Clauses',
  '当前定位': 'Focused Clause',
  '当前审查': 'Active Review',
  '规则预检': 'Rule Check',
  '输入安全扫描告警': 'Input Guard Alerts',
  'AI 审查': 'AI Review',
  'Agent 修订': 'Agent Revision',
  'AI 审批摘要': 'AI Approval Brief',
  'Agent 履约提取': 'Obligation Extraction',
  '履约提取': 'Obligation Extraction',
  '智能体处理中': 'Agent Processing',
  '工具记录': 'Tool Trace',
  '模拟查证': 'Simulated Check',
  '固定修订': 'Rule Revision',
  '智能体查证': 'Agent Verification',

  // Signing & Approval extras
  '获批版': 'APPROVED',
  '签署版': 'SIGNED',
  '送批版': 'LOCKED',
  '送审版': 'Submitted',
  '送审待核实': 'Pending Verify',
  '办理记录': 'Activity Log',
  '修订版': 'REVISED',
  '初稿版': 'DRAFT',
  '办理签署': 'Sign Now',
  '线上电子签署': 'Online E-Signing',
  '登记双方签署人并签发专属链接，双方完成签署后合同自动移交履约。': 'Register both signatories and issue 72h links. Once signed by both parties, the contract moves automatically to fulfillment.',
  '登记签署人': 'Register Signers',
  '双方电子签署': 'Dual E-Signing',
  '存证移交履约': 'Hash & Handover',
  '我方签署人': 'Our Signatory',
  '相对方签署人': 'Counterparty Signatory',
  '签署材料': 'Signing Materials',
  '签署凭证': 'Signing Proof',
  '签署存证': 'Hash Certificate',
  '签署日期': 'Signing Date',
  '法定代表人 / 授权代表': 'Authorized Representative',
  '登记签署': 'Register Signing',
  '撤销签署邀请': 'Revoke Invite',
  '签前退回修订': 'Reopen for Revision',
  '作废合同': 'Void Contract',
  '作废原因': 'Void Reason',
  '复制签署链接': 'Copy Signing Link',
  '已复制': 'Copied',

  // Fulfillment & Ledger
  '履约事项': 'Obligations',
  '任务计划': 'Action Plan',
  '确认履约义务': 'Confirm Obligations',
  '排除候选义务': 'Exclude Candidate',
  '确认无需跟踪义务': 'No Tracking Needed',
  '人工核对签署版': 'Verify Signed Version',
  '确认完成': 'Mark Complete',
  '提交复验': 'Resubmit Verification',
  '验收退回': 'Acceptance Rejected',
  '补充协议变更期限': 'Amend Deadline',
  '完成凭证': 'Completion Proof',
  '主要前置任务': 'Primary Dependency',
  '前置': 'Dependency',
  '合同归档': 'Archive Contract',
  '归档记录': 'Archive Record',
  '流转记录': 'Audit Trail',
  '导出 Word': 'Export DOCX',
  '合同编号': 'Contract ID',
  '合同名称': 'Contract Title',
  '合同类型': 'Contract Type',
  '合同金额': 'Contract Value',
  '合同价款': 'Contract Price',
  '相对方': 'Counterparty',
  '相对方待确认': 'Counterparty TBD',
  '我方': 'Our Party',
  '负责人': 'Owner',
  '版本': 'Version',
  '模型': 'Model',
  '操作': 'Actions',

  // Policy Library & Retrospective
  '停用此条': 'Disable Rule',
  '启用此条': 'Enable Rule',
  '新增条款': 'Add Rule',
  '一键沉淀至制度库': 'Promote to Policy Library',
  '复盘样本沉淀': 'Retrospective Samples',
  '未填占位符': 'Unfilled Placeholders',
  '模糊履约措辞': 'Ambiguous Performance Terms',
  '金额大小写不一致': 'Amount Text Mismatch',
  '「定金」法定上限提示': 'Deposit 20% Legal Cap',
  '商业授权 · 许可合规': 'Commercial Licensing · IP Compliance',
  '商业授权': 'Commercial Licensing',
  '许可合规': 'IP Compliance',
  '研发外包': 'R&D Outsourcing',
  '复核记录': 'Review Log',
  '复核记录 ›': 'Review Log ›',
  '选择文件': 'Choose File',
  '未选择文件': 'No file chosen',
  '变更事项书面说明并经双方书面确认': 'Written change notice signed by both parties',
  '本合同金额为人民币10,000元（大写：壹万元整）。': 'The total contract price is RMB 10,000 (Ten Thousand Yuan Only).',
  '合同总额为人民币10,000元（大写：人民币壹万元整）。': 'The total contract amount is RMB 10,000 (Ten Thousand Yuan Only).',
  '甲方在验收通过并收到等额发票后30个自然日内一次性付款。验收通过的凭证为第4条约定的《验收确认单》或视为验收通过的书面记录。': 'Party A shall make a lump-sum payment within 30 calendar days after acceptance and receipt of an equivalent invoice, evidenced by the Acceptance Confirmation under Clause 4 or written record of deemed acceptance.',
  '3.1 本合同劳务报酬总额为人民币 30,000 元（大写：叁万元整），为含税口径。': '3.1 Total service remuneration is RMB 30,000 (Thirty Thousand Yuan Only), tax-inclusive.',
  '3.2 付款安排：初稿经甲方确认后 5 个工作日内，甲方向乙方支付劳务报酬的 40%，即人民币 12,000 元；终稿交付并经甲方书面验收合格后 10 个工作日内，甲方支付尾款 60%，即人民币 18,000 元。': '3.2 Payment schedule: 40% (RMB 12,000) within 5 business days after initial draft confirmation; 60% (RMB 18,000) within 10 business days after written final acceptance.',
  '3.3 甲方依法就上述劳务报酬代扣代缴个人所得税，以税后金额支付乙方，并向乙方提供完税凭证或代扣代缴记录。': '3.3 Party A shall withhold and remit individual income tax as required by law, paying Party B the net amount with tax receipts.',
  '9.1 乙方无正当理由逾期交付成果超过【待确认】日的，甲方有权解除本合同并要求乙方返还已付款项及赔偿实际损失。': '9.1 If Party B delays delivery by more than [TBD] days without valid reason, Party A may terminate and claim refund plus actual damages.',
  '9.2 甲方逾期支付劳务报酬的，应按逾期金额每日【待确认】的标准向乙方支付违约金。': '9.2 If Party A delays payment, liquidated damages shall accrue daily at [TBD] of the overdue amount.',
  '【建议：如经办人希望在付款或验收后起算，可将起算点改为甲方支付许可费用之日或验收通过之日，请在签署前确认】本合同期限届满即终止，不自动续约。': '[Note: Confirm start date before signing if based on payment or acceptance.] This Contract terminates upon expiration with no auto-renewal.',
  '【待确认：保密期限】': '[TBD: Confidentiality Period]',
  '一方发现对方违反保密义务的，应书面通知对方，对方应在收到通知后【待确认】个工作日内停止披露并采取补救措施，并接受通知方复核。': 'Upon written notice of a confidentiality breach, the breaching party shall cease disclosure and remediate within [TBD] business days.',
  '上述联系人、电话、邮箱及地址作为双方合同通知与送达信息；一方变更的，应提前【待核实：变更通知提前期限】书面通知另一方，未通知的，按原信息送达仍视为有效。': 'The above contacts serve as official notice addresses; changes require [TBD] advance written notice, otherwise prior addresses remain valid.',
  '乙方应于【待确认】前完成账号开通并向甲方提供账号清单。': 'Party B shall provision accounts and deliver the account list by [TBD].',
  '乙方应于本合同生效后15个工作日内完成部署。': 'Party B shall complete deployment within 15 business days after this Contract takes effect.',
  '乙方应在甲方付款前开具【待确认：发票类型，如增值税专用发票/增值税普通发票】并交付甲方；因乙方未按约定开具发票导致甲方付款延迟的，不视为甲方违约。': 'Party B shall issue a [TBD: VAT invoice] before payment; payment delays caused by missing invoices do not constitute breach by Party A.',
  '乙方收款账户信息为【待确认】。': 'Party B bank account details: [TBD].',
  '乙方逾期提交部署报告或部署不符合第2条约定的，甲方可书面要求乙方在【待确认】个工作日内整改，整改后按第4条重新测试；整改后仍不合格的，责任承担方式：【待确认】。': 'If deployment is delayed or non-compliant with Clause 2, Party B shall rectify within [TBD] business days and retest under Clause 4; further failure liability: [TBD].',
  '付款方式、收款账户及发票开具：【待确认】。': 'Payment method, bank account, and invoicing: [TBD].',
  '付款方式及收款账户为【待确认】。': 'Payment method and bank account: [TBD].',
  '任何一方希望续约的，应于期限届满前30日向对方发出书面续约意向，双方另行协商续约期限、账号数量、续约费用【待核实：续约费用及税率】及其他条件并签署书面续约协议；未在期限届满前签署书面续约协议的，期限届满后许可自动终止，甲方应停止使用许可软件并注销或交回账号。': 'Either party wishing to renew shall give 30 days written notice before expiry to negotiate renewal terms and fees ([TBD]); otherwise the license terminates automatically upon expiry.',
  '保密信息范围：【待确认】；保密期限：【待确认】；例外情形：【待确认】；披露限制：【待确认】。': 'Confidential scope: [TBD]; Period: [TBD]; Exceptions: [TBD]; Disclosure limits: [TBD].',
  '双方保密信息范围、【待确认：保密期限】、例外情形及违约责任：【待确认：具体内容】。': 'Confidential scope, [TBD: period], exceptions, and breach liability: [TBD].',
  '双方对履行合同知悉的商业秘密、技术资料、数据等承担保密义务，保密范围、期限及例外为【待确认】。': 'Both parties shall keep trade secrets, technical materials, and data confidential; scope, period, and exceptions: [TBD].',
  '双方应按前述确认的进度推进部署工作；任一方需调整进度的，应提前书面通知另一方并经书面确认，调整后的期限作为本条约定的期限。': 'Both parties shall follow the confirmed deployment schedule; any adjustment requires prior written notice and mutual written confirmation.',
  '双方的通知与送达信息以本合同首部所载联系人、电话、邮箱及地址为准，一方变更的，应提前【待确认：变更通知提前期限】书面通知另一方，未通知的，按原信息送达仍视为有效。': 'Official notice details follow the preamble; changes require [TBD] prior written notice, otherwise prior details remain valid.',
  '受影响方应在不可抗力发生后【待确认：通知期限】日内书面通知另一方，并在【待确认：证明提交期限】日内提供有权机构出具的证明材料；未按期通知或提供证明的，不得主张免责。': 'The affected party shall notify the other in writing within [TBD] days of force majeure and submit official proof within [TBD] days to claim exemption.',
  '本合同自双方法定代表人或授权代表签字并加盖公章或合同专用章之日起生效；双方签署日期不一致的，以最后一方完成签署并盖章之日为合同生效日期，实际生效日期为2026.11.24。': 'Effective upon signature and seal by both authorized representatives (later date governs); actual effective date: 2026.11.24.',
  '甲方在乙方完成50个实名账号开通并收到乙方开具的合规发票后10个工作日内，向乙方支付上述许可费用。': 'Party A shall pay the license fee within 10 business days after provisioning of 50 named accounts and receipt of a compliant invoice.',
  '甲方在测试通过并签署验收报告，且收到乙方按第6条开具的合法有效发票后30日内，以【待确认：银行转账】方式支付合同价款至乙方以下账户：户名【待确认：乙方账户名】，开户行【待确认：乙方开户行】，账号【待确认：乙方账号】。': 'Party A shall pay via [TBD: bank transfer] within 30 days after signed acceptance and receipt of a compliant invoice under Clause 6 to Party B account [TBD].',
  '甲方在账号开通后【待确认】日内进行验收，验收标准为【待确认】。': 'Party A shall conduct acceptance within [TBD] days after account activation per [TBD] criteria.',
  '甲方对部署成果进行测试，测试范围、标准、方法及期限为【待确认】。': 'Party A shall test deployment deliverables; scope, standards, methods, and timeline: [TBD].',
  '甲方应按【待确认：配合事项、资料清单及提供时限】提供必要配合、环境及资料；因甲方未按期提供导致部署延误的，乙方交付期限相应顺延。': 'Party A shall provide cooperation, environment, and materials per [TBD]; delays by Party A extend Party B delivery accordingly.',
  '甲方负责组织验收，验收标准、验收流程、验收期限及整改安排为【待确认】。': 'Party A organizes acceptance; criteria, process, timeline, and remediation: [TBD].',
  '甲方逾期付款的，按【待确认】标准承担逾期责任。': 'For overdue payments, Party A bears late liability per [TBD].',
  '甲方逾期付款的，每逾期一日，按逾期付款金额的【待确认：逾期付款违约金日比例】向乙方支付违约金。': 'For overdue payments, Party A shall pay daily liquidated damages at [TBD] of the overdue amount.',
  '许可期限为一年，自乙方完成50个实名账号开通之日（以乙方提供的账号清单所载开通日期为准）起算，至次年对应日的前一日止。': 'License term is one year starting from activation of 50 named accounts per Party B account list through the day prior to the next anniversary.',
  '验收不合格的，乙方应在【待确认：整改期限】日内整改并申请复核，整改后仍不合格的，甲方有权要求乙方减少价款或解除合同。': 'If acceptance fails, Party B shall rectify within [TBD] days for re-review; if still failing, Party A may reduce price or terminate.',
  '验收不合格的，甲方应书面列明不合格事项，乙方应在【待确认】期限内完成整改并提交整改报告，甲方在【待确认】期限内对整改结果复核；复核通过的签署验收报告，复核仍不合格的按本合同违约责任条款处理。': 'If acceptance fails, Party A shall list defects in writing; Party B shall rectify within [TBD] for re-review, failing which breach remedies apply.',
  '验收通过并签署验收报告后30天内，甲方一次性支付。': 'Party A shall make a lump-sum payment within 30 days after passing acceptance and signing the acceptance report.',
  '甲方完成测试并签署验收报告后30日内向乙方付款；付款方式、收款账户及付款前提：【待确认】。': 'Party A shall pay Party B within 30 days after testing and signing the acceptance report; payment method, bank account, and preconditions: [TBD].',
  '（一）初稿经甲方书面确认后5个工作日内，甲方支付总劳务费的40%，即人民币12,000元；（二）终稿交付并经甲方...': '(1) Within 5 business days after written confirmation of the initial draft, Party A pays 40% (RMB 12,000); (2) Upon final delivery and Party A…',
  '（一）初稿经甲方书面确认后5个工作日内，甲方支付总劳务费的40%，即人民币12,000元；（二）终稿交付并经甲方…': '(1) Within 5 business days after written confirmation of the initial draft, Party A pays 40% (RMB 12,000); (2) Upon final delivery and Party A…',
  '（一）初稿经甲方书面确认后5个工作日内，甲方支付总劳务费的40%，即人民币12,000元；（二）终稿交付并经甲方': '(1) Within 5 business days after written confirmation of the initial draft, Party A pays 40% (RMB 12,000); (2) Upon final delivery and Party A…',

  // Common Actions & UI
  '全部': 'All',
  '查看': 'View',
  '返回': 'Back',
  '返回合同列表': 'Back to List',
  '关闭': 'Close',
  '取消': 'Cancel',
  '确认': 'Confirm',
  '保存': 'Save',
  '正在保存': 'Saving…',
  '正在提交': 'Submitting…',
  '刷新': 'Refresh',
  '重新执行': 'Retry',
  '清除搜索': 'Clear Search',
  '搜索合同': 'Search contracts',
  '没有匹配的合同': 'No matching contracts',
  '暂无记录': 'No records yet',
  '历史会话': 'Chat History',
  '新会话': 'New Chat',
  '选择合同': 'Select Contract',
  '合同直达': 'Jump to Contract',
  '更新合同记录': 'Update Record',
  '更新合同类型': 'Update Type',
  '修订工作区': 'Revision Studio',
  '确认修订依据': 'Confirm Basis',
  '保存其余角色的初始账号': 'Save Initial Role Accounts',
  '已保存': 'Saved',
  '文件解析失败': 'File parsing failed',

  // Domain Terms (Common Chips / Labels)
  '劳务合同': 'Labor Service',
  '技术服务与运维': 'Tech Service & Ops',
  '采购合同': 'Procurement',
  '软件许可': 'Software License',
  '保密协议': 'NDA',
  '交付': 'Delivery',
  '验收': 'Acceptance',
  '付款': 'Payment',
  '结算': 'Settlement',
  '支付': 'Payment',
  '期限': 'Term',
  '有效期': 'Validity',
  '知识产权': 'IP Rights',
  '保密': 'Confidentiality',
  '违约': 'Breach & Liability',
  '解除': 'Termination',
  '争议': 'Dispute',
  '管辖': 'Jurisdiction',
  '费用': 'Fees',
  '金额': 'Amount',
  '总价': 'Total Price',
  '总额': 'Total Amount',
  '首期': 'Initial Payment',
  '尾款': 'Final Payment',
  '人民币': 'CNY',
  '工作日': 'Business Days',
  '日内': 'Days',
}

// Dynamic regex patterns for parameterized labels
const PATTERN_RULES: Array<[RegExp, (...args: string[]) => string]> = [
  [/^以「(.+?)」进入工作台$/, (_, r) => `Enter as ${translateString(r)}`],
  [/^起草任务\s*(\d+)$/, (_, n) => `Draft Task ${n}`],
  [/^获批版\s*V(\d+)$/i, (_, v) => `Approved V${v}`],
  [/^签署版\s*V(\d+)$/i, (_, v) => `Signed V${v}`],
  [/^送批版\s*V(\d+)$/i, (_, v) => `Submitted V${v}`],
  [/^送审版\s*V(\d+)$/i, (_, v) => `Review V${v}`],
  [/^V(\d+)\s*正式签署文本$/i, (_, v) => `V${v} Signed Final Text`],
  [/^V(\d+)\s*待审批文本$/i, (_, v) => `V${v} Pending Approval`],
  [/^V(\d+)\s*审查文本$/i, (_, v) => `V${v} Review Draft`],
  [/^原条款\s*·\s*V(\d+)$/i, (_, v) => `Original · V${v}`],
  [/^提交\s*V(\d+)$/i, (_, v) => `Submit V${v}`],
  [/^生成\s*V(\d+)(\s*→)?$/i, (_, v, arr) => `Create V${v}${arr || ''}`],
  [/^批准\s*V(\d+)\s*并交经办人签署$/i, (_, v) => `Approve V${v} & Send to Sign`],
  [/^第\s*(\d+)\s*条\s*↗$/, (_, n) => `Clause ${n} ↗`],
  [/^第\s*(\d+)\s*条\s+(.+)$/, (_, n, h) => `Clause ${n} · ${translateString(h)}`],
  [/^第\s*(\d+)\s*条$/, (_, n) => `Clause ${n}`],
  [/^本轮共\s*(\d+)\s*项修改意见$/, (_, n) => `${n} revision comments this round`],
  [/^涉及第\s*([0-9、,\s]+)\s*条，请前往「合同审查与修改」逐条核对并采纳修订。?$/, (_, nums) => `Covers Clauses ${nums.replace(/、/g, ', ')} — go to Revisions to review and apply.`],
  [/^(\d+)\s*项高风险提醒$/, (_, n) => `${n} High Risks`],
  [/^(\d+)\s*项保留意见\s*›?$/, (_, n) => `${n} Kept Notes ›`],
  [/^(\d+)\s*高危$/, (_, n) => `${n} High`],
  [/^(\d+)\s*项未完成$/, (_, n) => `${n} Pending`],
  [/^\/\s*(\d+)\s*项$/, (_, n) => `/ ${n} items`],
  [/^\/\s*(\d+)\s*已完成$/, (_, n) => `/ ${n} done`],
  [/^(\d{2}\/\d{2}\s+\d{2}:\d{2})\s*送审$/, (_, dt) => `Submitted ${dt}`],
  [/^线上签署合同-V(\d+)\.html(\s*↓)?$/i, (_, v, arr) => `Online-Signed-Contract-V${v}.html${arr || ''}`],
  [/^⚡\s*(.+?)\s+Skill$/i, (_, name) => `⚡ ${translateString(name)} Skill`],
  [/^(\d+)\s*份制度$/, (_, n) => `${n} Policies`],
  [/^(\d+)\s*条生效条款$/, (_, n) => `${n} Active Rules`],
  [/^(\d+)\s*条款$/, (_, n) => `${n} clauses`],
  [/^(\d+)\s*条正文$/, (_, n) => `${n} Clauses`],
  [/^(\d+)\s*份附件$/, (_, n) => `${n} Exhibits`],
  [/^(\d+)\s*项风险$/, (_, n) => `${n} Risks`],
  [/^获批于\s*(.+)$/, (_, t) => `Approved ${t}`],
  [/^更新于\s*(.+)$/, (_, t) => `Updated ${t}`],
  [/^创建于\s*(.+)$/, (_, t) => `Created ${t}`],
  [/^送审于\s*(.+)$/, (_, t) => `Submitted ${t}`],
  [/^签署于\s*(.+)$/, (_, t) => `Signed ${t}`],
  [/^归档于\s*(.+)$/, (_, t) => `Archived ${t}`],
  [/^退回于\s*(.+)$/, (_, t) => `Returned ${t}`],
  [/^(\d+)\s*条$/, (_, n) => `${n} rules`],
  [/^(\d+)\s*处$/, (_, n) => `${n} refs`],
  [/^(\d+)\s*项$/, (_, n) => `${n} items`],
  [/^(\d+)\s*份$/, (_, n) => `${n} contracts`],
  [/^附件\s*(\S+)\s*·\s*(.+)$/, (_, id, h) => `Exhibit ${id} · ${h}`],
  [/^(.+?)\s+在线$/, (_, name) => `${name} Online`],
  [/^(.+?)\s+未配置$/, (_, name) => `${name} Offline`],
  [/^(.+?)\s+配置$/, (_, name) => `${name} Setup`],
  [/^⚠\s*输入安全扫描发现\s*(\d+)\s*项异常（已清洗）$/, (_, n) => `⚠ Input Guard flagged ${n} anomalies (sanitized)`],
  [/^共\s*(\d+)\s*份合同$/, (_, n) => `${n} Contracts`],
  [/^共\s*(\d+)\s*条现行生效条款$/, (_, n) => `${n} active rules`],
  [/^共\s*(\d+)\s*项$/, (_, n) => `${n} items`],
  [/^共\s*(\d+)\s*条$/, (_, n) => `${n} Total`],
  [/^其余\s*(\d+)\s*项意见\s*·\s*点击进入逐条核对$/, (_, n) => `+${n} more comments · Click to review all`],
  [/^其余\s*(\d+)\s*项风险提示请在审查台逐条对照处理$/, (_, n) => `+${n} more risks · Open Review Desk to inspect all`],
  [/^AI\s*检出\s*(\d+)\s*项$/, (_, n) => `AI Found ${n}`],
  [/^查看全部\s*(\d+)\s*项\s*→$/, (_, n) => `View All ${n} →`],
  [/^(\d+)\s*类$/, (_, n) => `${n} types`],
  [/^(\d+)\s*次$/, (_, n) => `${n} times`],
  [/^全部\s*\((\d+)\)$/, (_, n) => `All (${n})`],
  [/^仅看改动\s*\((\d+)\)$/, (_, n) => `Changed (${n})`],
  [/^(\d+\/\d+)\s*有改动$/, (_, frac) => `${frac} Changed`],
  [/^审查依据\s*\((\d+)\)(\s*[▾▼])?$/, (_, n, c) => `Review Basis (${n})${c || ''}`],
  [/^前置[:：]\s*(.+?)(\s*↗)?$/, (_, body, arr) => `Prereq: ${translateString(body)}${arr || ''}`],
  [/^（一）初稿经甲方书面确认后5个工作日内[\s\S]*$/, () => '(1) Within 5 business days after written confirmation of the initial draft, Party A shall pay 40% (RMB 12,000); (2) Within 10 business days after final delivery and written acceptance by Party A, Party A shall pay the remaining 60% (RMB 18,000).'],
  [/^全部\s*(\d+)$/, (_, n) => `All ${n}`],
  [/^(\d+)\s*版留痕$/, (_, n) => `${n} versions`],
  [/^共\s*(\d+)\s*版$/, (_, n) => `${n} versions`],
  [/^(\d+)\s*版$/, (_, n) => `${n} ${n === '1' ? 'ver.' : 'vers.'}`],
  [/^编号\s*(\d+)$/, (_, n) => `No. ${n}`],
  [/^高危规则\s*(\d+)(\s*[▾▼])?$/, (_, n, c) => `High Rules ${n}${c || ''}`],
  [/^退回经办\s*(\d+)\s*条$/, (_, n) => `Returned ${n}`],
  [/^已审\s*(\d+\/\d+)$/, (_, frac) => `Reviewed ${frac}`],
  [/^另有\s*(\d+)\s*条高敏项须逐条核对$/, (_, n) => `${n} high-risk items require item-by-item check`],
  [/^履约\s*(\d+\/\d+)$/, (_, frac) => `${frac} done`],
  [/^(\d+)\s*条记录$/, (_, n) => `${n} ${n === '1' ? 'record' : 'records'}`],
  [/^(\d+)\s*项履约已闭环$/, (_, n) => `${n} obligations closed`],
  [/^(\d{4})年(\d{1,2})月(\d{1,2})日$/, (_, y, m, d) => {
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    return `${months[Math.max(0, Math.min(11, Number(m) - 1))]} ${Number(d)}, ${y}`
  }],
  [/^相对方[:：\s]+(.+)$/, (_, party) => `Counterparty: ${translateString(party)}`],
  [/^(.+?)\s+Skill$/i, (_, name) => `${translateString(name)} Skill`],
  [/^AI Tip[:：]\s*(.+)$/i, (_, body) => `AI Tip: ${translateString(body)}`],
  [/^立场[:：]\s*(.+)$/, (_, stance) => `Position: ${translateString(stance)}`],
  [/^技能[:：]\s*(.+)$/, (_, sk) => `Skill: ${translateString(sk)}`],
  [/^自动匹配\s*·\s*(.+)$/, (_, sk) => `Auto-Match · ${translateString(sk)}`],
  [/^待确认事项\s*·\s*(\d+)\s*项$/, (_, n) => `Pending Facts · ${n}`],
  [/^规则预检\s*·\s*(\d+)\s*项$/, (_, n) => `Rule Alerts · ${n}`],
  [/^已提交法务审查。?$/, () => 'Submitted for legal review.'],
]

const originalTextMap = new WeakMap<Text, string>()
const originalAttrMap = new WeakMap<Element, Record<string, string>>()
const TRANSLATABLE_ATTRS = ['placeholder', 'title', 'aria-label'] as const

function hasChinese(str: string): boolean {
  return /[\u4e00-\u9fff]/.test(str)
}

// Merge base exact dictionary with full generated dictionary
const DICTIONARY: Record<string, string> = {
  ...FULL_EN_DICT,
  ...EXACT_MAP,
}

// Whitespace-insensitive lookup table (handles double spaces / line wraps in DB snippets)
const NORM_DICTIONARY: Record<string, string> = {}
for (const [k, v] of Object.entries(DICTIONARY)) {
  NORM_DICTIONARY[k.replace(/\s+/g, '')] = v
}

export function translateString(raw: string): string {
  if (!raw || !hasChinese(raw)) return raw
  const trimmed = raw.trim()
  if (!trimmed) return raw

  const lead = raw.slice(0, raw.indexOf(trimmed))
  const trail = raw.slice(raw.indexOf(trimmed) + trimmed.length)

  // 1. Exact dictionary match (or whitespace-insensitive match)
  if (DICTIONARY[trimmed]) {
    return lead + DICTIONARY[trimmed] + trail
  }
  const compact = trimmed.replace(/\s+/g, '')
  if (NORM_DICTIONARY[compact]) {
    return lead + NORM_DICTIONARY[compact] + trail
  }

  // 1b. Trailing colon (e.g. "作废原因：")
  if (trimmed.endsWith('：') || trimmed.endsWith(':')) {
    const base = trimmed.slice(0, -1).trim()
    if (DICTIONARY[base]) {
      return lead + DICTIONARY[base] + ': ' + trail
    }
  }

  // 1c. Parenthesized text (e.g. "（已清洗）")
  if ((trimmed.startsWith('（') && trimmed.endsWith('）')) || (trimmed.startsWith('(') && trimmed.endsWith(')'))) {
    const inner = trimmed.slice(1, -1).trim()
    const trInner = translateString(inner)
    if (trInner !== inner) {
      return lead + '(' + trInner + ')' + trail
    }
  }

  // 2. Pattern rules
  for (const [re, fn] of PATTERN_RULES) {
    const m = trimmed.match(re)
    if (m) {
      return lead + fn(...m) + trail
    }
  }

  // 3. Compound split by '·' (with flexible spaces), ' / ', or '｜'
  if (trimmed.includes('·')) {
    const parts = trimmed.split(/\s*·\s*/)
    const mapped = parts.map(p => translateString(p))
    if (mapped.some((p, i) => p !== parts[i])) {
      return lead + mapped.join(' · ') + trail
    }
  }
  for (const sep of [' / ', '｜', ' | ']) {
    if (trimmed.includes(sep)) {
      const parts = trimmed.split(sep)
      const mapped = parts.map(p => translateString(p))
      if (mapped.some((p, i) => p !== parts[i])) {
        return lead + mapped.join(sep === '｜' ? ' | ' : sep) + trail
      }
    }
  }

  // 4. Truncated preview prefix lookup (normalize whitespace so single/double spaces always match)
  if (trimmed.endsWith('...') || trimmed.endsWith('…')) {
    const stem = trimmed.replace(/(?:\.\.\.|…)+$/, '').replace(/\s+/g, '').trim()
    if (stem.length >= 8) {
      for (const [k, v] of Object.entries(DICTIONARY)) {
        if (k.replace(/\s+/g, '').startsWith(stem)) {
          const maxLen = Math.max(72, Math.round(stem.length * 2.4))
          const clipped = v.length > maxLen ? v.slice(0, maxLen).trimEnd() + '…' : v
          return lead + clipped + trail
        }
      }
    }
  }

  return raw
}

function isSkippedTextContainer(el: Element | null): boolean {
  if (!el) return true
  const tag = el.tagName
  if (tag === 'SCRIPT' || tag === 'STYLE' || tag === 'CODE' || tag === 'PRE' || tag === 'TEXTAREA') {
    return true
  }
  return Boolean(el.closest('[data-no-i18n]'))
}

function isSkippedAttrElement(el: Element | null): boolean {
  if (!el) return true
  const tag = el.tagName
  if (tag === 'SCRIPT' || tag === 'STYLE' || tag === 'CODE' || tag === 'PRE') {
    return true
  }
  return Boolean(el.closest('[data-no-i18n]'))
}

function processTextNode(node: Text, lang: Locale) {
  const parent = node.parentElement
  if (isSkippedTextContainer(parent)) return

  if (lang === 'en') {
    const current = node.nodeValue ?? ''
    if (!originalTextMap.has(node)) {
      if (!hasChinese(current)) return
      originalTextMap.set(node, current)
    } else if (hasChinese(current) && current !== originalTextMap.get(node)) {
      // Vue updated the Chinese reactive text dynamically
      originalTextMap.set(node, current)
    }
    const orig = originalTextMap.get(node)!
    const translated = translateString(orig)
    if (translated !== current) {
      node.nodeValue = translated
    }
  } else {
    const orig = originalTextMap.get(node)
    if (orig !== undefined && node.nodeValue !== orig) {
      node.nodeValue = orig
    }
  }
}

function processElementAttrs(el: Element, lang: Locale) {
  if (isSkippedAttrElement(el)) return
  let saved = originalAttrMap.get(el)
  for (const attr of TRANSLATABLE_ATTRS) {
    const val = el.getAttribute(attr)
    if (val === null) continue
    if (lang === 'en') {
      if (!saved) {
        saved = {}
        originalAttrMap.set(el, saved)
      }
      if (!(attr in saved) || (hasChinese(val) && val !== saved[attr])) {
        if (hasChinese(val)) saved[attr] = val
      }
      if (saved[attr]) {
        const tr = translateString(saved[attr])
        if (tr !== val) el.setAttribute(attr, tr)
      }
    } else if (saved && attr in saved) {
      if (val !== saved[attr]) el.setAttribute(attr, saved[attr])
    }
  }
}

function walkAndApply(root: Node, lang: Locale) {
  if (root.nodeType === Node.TEXT_NODE) {
    processTextNode(root as Text, lang)
    return
  }
  if (root.nodeType !== Node.ELEMENT_NODE && root.nodeType !== Node.DOCUMENT_NODE) return

  if (root.nodeType === Node.ELEMENT_NODE) {
    const el = root as Element
    if (isSkippedAttrElement(el)) return
    processElementAttrs(el, lang)
  }

  const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT)
  let current = walker.nextNode()
  while (current) {
    if (current.nodeType === Node.TEXT_NODE) {
      processTextNode(current as Text, lang)
    } else if (current.nodeType === Node.ELEMENT_NODE) {
      processElementAttrs(current as Element, lang)
    }
    current = walker.nextNode()
  }
}

let observer: MutationObserver | null = null
let pendingNodes = new Set<Node>()
let scheduled = false

function flushMutations() {
  scheduled = false
  if (locale.value !== 'en') {
    pendingNodes.clear()
    return
  }
  const batch = Array.from(pendingNodes)
  pendingNodes.clear()
  for (const n of batch) {
    if (document.contains(n)) {
      walkAndApply(n, 'en')
    }
  }
}

function syncDocumentMeta(lang: Locale) {
  document.documentElement.lang = lang === 'en' ? 'en' : 'zh-CN'
  document.title = lang === 'en' ? 'MoLv · Contract AI Risk Hub' : '墨律 · 智能合同风控中枢'
}

export function setLocale(next: Locale) {
  if (locale.value === next) return
  locale.value = next
  try {
    localStorage.setItem(STORAGE_KEY, next)
  } catch {}
  syncDocumentMeta(next)
  if (typeof document !== 'undefined' && document.body) {
    walkAndApply(document.body, next)
  }
}

export function toggleLocale() {
  setLocale(locale.value === 'zh' ? 'en' : 'zh')
}

let fetchPatched = false

function patchFetchLocaleHeader() {
  if (fetchPatched || typeof window === 'undefined' || typeof window.fetch !== 'function') return
  fetchPatched = true
  const rawFetch = window.fetch.bind(window)
  window.fetch = (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
    if (url.startsWith('/api/') || url.includes('/api/')) {
      const headers = new Headers(init?.headers || (input instanceof Request ? input.headers : undefined))
      headers.set('X-MoLv-Locale', locale.value)
      return rawFetch(input, { ...init, headers })
    }
    return rawFetch(input, init)
  }
}

export function installDomI18n() {
  if (typeof window === 'undefined' || observer) return
  patchFetchLocaleHeader()
  syncDocumentMeta(locale.value)

  observer = new MutationObserver((records) => {
    if (locale.value !== 'en') return
    for (const r of records) {
      if (r.type === 'characterData' && r.target) {
        pendingNodes.add(r.target)
      } else if (r.type === 'childList') {
        r.addedNodes.forEach(n => pendingNodes.add(n))
      }
    }
    if (!scheduled && pendingNodes.size > 0) {
      scheduled = true
      queueMicrotask(flushMutations)
    }
  })

  observer.observe(document.body, {
    childList: true,
    subtree: true,
    characterData: true,
  })

  if (locale.value === 'en') {
    requestAnimationFrame(() => walkAndApply(document.body, 'en'))
  }
}
