# Cloud Job Application Skill

云端网申助手：将简历资料整理、本人登录接管、表单辅助填写和投递记录串成可复用的 Agent Skill。

## 工作流程

上传 PDF / DOCX → 宿主 AI 提取并核对资料 → 选择岗位及附件 → 创建云浏览器 → 本人登录 → 观察并映射表单 → 审阅填写计划 → 辅助填写 → 本人核对并提交。

## 快速体验

需要 Python 3.11+。

```bash
git clone https://github.com/njjjna/cloud-job-application-skill.git
cd cloud-job-application-skill
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
python scripts/assistant.py demo
python scripts/assistant.py serve
```

打开 serve 打印的 localhost 私密链接，可体验上传、资料编辑、模拟登录和预览。演示不会连接招聘平台或提交申请。

## 作为 Skill 使用

将完整目录放入支持 Agent Skills 的宿主技能目录，读取 [SKILL.md](SKILL.md)。宿主需要 Python 执行、文件访问及网络能力。AI 语义提取和岗位判断由宿主提供，本项目不内置独立模型服务。

## 真实云端执行

适配 Browserbase。用户在执行环境中自行配置 BROWSERBASE_API_KEY 和 BROWSERBASE_PROJECT_ID。云会话可能计费，默认限制 15 分钟。具体命令见 [运行说明](references/runtime.md)，字段规则见 [映射说明](references/forms.md)。

本人扫码或输入凭据完成登录；程序不保存密码和验证码，不处理 CAPTCHA，不点击最终提交按钮。

## 验证与边界

```bash
python -m unittest discover -s scripts/tests -v
```

初版 19 项单元/模拟测试通过。真实 Chromium 表单测试为可选测试，需允许启动浏览器的环境；真实云账号和招聘网站兼容性尚未完成端到端验证。

支持已观察的文本框、原生下拉框和附件上传。复杂控件及敏感字段交由用户处理。包括资料来源检查、附件哈希核验、页面变化检查、部分失败报告和重复投递记录检查。

这是一份可运行的辅助流程原型，不是已部署的多用户服务，也不承诺所有招聘网站开箱即用。

## 目录

- SKILL.md：Agent 执行流程
- scripts/assistant.py：命令行执行器与本地演示服务
- scripts/tests/：测试
- assets/：演示界面与虚构资料样例
- references/：运行及字段映射说明
- agents/：Skill 界面配置

不要将真实简历、个人资料、会话文件、cookies 或 API 密钥提交到仓库。

## License

MIT。
