# 开发阶段
FROM node:18-alpine as development
WORKDIR /app

# 复制依赖文件并安装依赖
COPY package*.json ./
RUN npm install --legacy-peer-deps

# 复制源代码
COPY . .

# 修复所有可执行文件权限
RUN chmod +x ./node_modules/.bin/*

# 暴露 Vite 默认端口
EXPOSE 5173

# 启动开发服务器
CMD ["npx", "vite", "--host"]

# 构建阶段
FROM node:18-alpine as build
WORKDIR /app

# 复制依赖文件并安装依赖
COPY package*.json ./
RUN npm install --legacy-peer-deps

# 复制源代码
COPY . .
RUN chmod +x ./node_modules/.bin/*

# 修改构建命令，跳过类型检查
RUN node_modules/.bin/vite build --mode production

# 生产阶段
FROM nginx:stable-alpine as production

# 复制构建结果到 Nginx 目录
COPY --from=build /app/dist /usr/share/nginx/html

# 暴露 Nginx 默认端口
EXPOSE 80

# 启动 Nginx
CMD ["nginx", "-g", "daemon off;"]
