// Provider diagnostics also occur in historical job records. Keep the reason visible.
export function serviceMessage(message:string) {
  return message.replace(/DEEPSEEK_API_KEY/gi,'模型密钥')
    .replace(/DSH_MODEL/g,'模型名称')
    .replace(/(?:DeepSeek\s+)?Harness/gi,'智能体运行环境')
    .replace(/DeepSeek/gi,'模型服务')
}
