import fs from 'fs-extra';
import path from 'path';
import YAML from 'yaml';

export const extensionName = /^[A-Za-z0-9][A-Za-z0-9_-]*$/;
export const apiVersion = '1.0';

interface ExtensionConfig {
  name: string;
  version: string;
  description?: string;
  usePython: boolean;
  pythonDependencies: string;
  useWebUI: boolean;
}

export async function generateExtensionTemplate(
  projectDir: string, 
  config: ExtensionConfig
): Promise<void> {
  if (!extensionName.test(config.name)) {
    throw new Error('扩展名称必须以英文字母或数字开头，只可包含英文字母、数字、下划线和短横线');
  }
  // 创建基本目录结构
  if (config.useWebUI) {
    await fs.ensureDir(path.join(projectDir, 'src'));
    await fs.ensureDir(path.join(projectDir, 'dist'));
  }
  
  // 生成 ssextension.yaml
  const yamlConfig: any = {
    name: config.name,
    version: config.version,
    api_version: apiVersion,
    server: { main: '' },
    web_ui: { dist: '' }
  };
  
  if (config.description) {
    yamlConfig.description = config.description;
  }
  
  if (config.usePython) {
    yamlConfig.server = {
      venv: 'shared',
      main: `${config.name.toLowerCase()}_extension.py`
    };
    
    if (config.pythonDependencies) {
      yamlConfig.server.dependencies = config.pythonDependencies
        .split(',')
        .map(dep => dep.trim())
        .filter(dep => dep);
    }
    
    // 创建 Python 模板文件
    const pyFileName = `${config.name.toLowerCase()}_extension.py`;
    const pyContent = `
from fastapi import APIRouter

app = APIRouter()


@app.get("/hello")
def hello():
    return {
        "name": "${config.name}",
        "version": "${config.version}"
    }
`;
    await fs.writeFile(path.join(projectDir, pyFileName), pyContent.trim());
  }
  
  if (config.useWebUI) {
    yamlConfig.web_ui = {
      dist: 'dist/',
      mount: 'ui'
    };
    
    // 创建 package.json
    const packageJson = {
      name: config.name.toLowerCase(),
      version: config.version,
      private: true,
      scripts: {
        build: "tsc",
        package: "tsc"
      },
      devDependencies: {
        typescript: "^5.0.0"
      }
    };
    await fs.writeFile(
      path.join(projectDir, 'package.json'),
      JSON.stringify(packageJson, null, 2)
    );
    
    // 创建 tsconfig.json
    const tsConfig = {
      compilerOptions: {
        target: "ES2020",
        useDefineForClassFields: true,
        module: "ESNext",
        lib: ["ES2020", "DOM", "DOM.Iterable"],
        skipLibCheck: true,
        moduleResolution: "bundler",
        resolveJsonModule: true,
        isolatedModules: true,
        noEmit: false,
        outDir: "./dist",
        strict: true,
      },
      include: ["src"]
    };
    await fs.writeFile(
      path.join(projectDir, 'tsconfig.json'),
      JSON.stringify(tsConfig, null, 2)
    );
    
    // 创建简单的入口文件
    const mainTs = `
// ${config.name} Extension

export function init() {
  console.log("${config.name} Extension Initialized");
  return {
    name: "${config.name}",
    version: "${config.version}"
  };
}
`;
    await fs.writeFile(path.join(projectDir, 'src', 'main.ts'), mainTs.trim());
  }
  
  // 写入配置文件
  await fs.writeFile(
    path.join(projectDir, 'ssextension.yaml'),
    YAML.stringify(yamlConfig)
  );
  
  // 创建 README.md
  const readme = `# ${config.name} 扩展

${config.description || ''}

## 开发

SSUI 插件 API ${apiVersion}。审阅代码后将扩展目录放在 SSUI 的 extensions 下，将其绝对路径加入 SSUI_TRUSTED_EXTENSIONS，重启 Server 和 Executor。
${config.usePython ? '后端示例入口为 GET /extension/' + config.name + '/hello。' : ''}
${config.useWebUI ? '前端模块路径为 /extension/' + config.name + '/ui/main.js。' : ''}

${config.useWebUI ? '运行 `npm install` 安装依赖。\n\n运行 `npm run build` 构建前端。\n\n' : ''}运行 \`ssext package\` 打包扩展。
`;
  await fs.writeFile(path.join(projectDir, 'README.md'), readme);
}
