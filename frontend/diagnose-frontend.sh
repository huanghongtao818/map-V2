#!/bin/bash

echo "🔍 前端诊断脚本"
echo "================"

# 1. 检查构建文件
echo ""
echo "1️⃣ 检查构建文件:"
if [ -f "/mnt/part2/map-V2/frontend/dist/index.html" ]; then
    echo "✅ index.html 存在"
    echo "   时间: $(stat -c %y /mnt/part2/map-V2/frontend/dist/index.html)"
else
    echo "❌ index.html 不存在"
fi

if [ -f "/mnt/part2/map-V2/frontend/dist/assets/index-LNyosLSB.js" ]; then
    SIZE=$(stat -c %s /mnt/part2/map-V2/frontend/dist/assets/index-LNyosLSB.js)
    echo "✅ index-LNyosLSB.js 存在 (大小: $SIZE 字节)"
    echo "   MD5: $(md5sum /mnt/part2/map-V2/frontend/dist/assets/index-LNyosLSB.js | cut -d' ' -f1)"
else
    echo "❌ index-LNyosLSB.js 不存在"
fi

# 2. 检查网络连接
echo ""
echo "2️⃣ 检查网络连接:"
HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://192.168.202.8:8077/)
if [ "$HTTP_CODE" = "200" ]; then
    echo "✅ 首页可访问 (HTTP $HTTP_CODE)"
else
    echo "❌ 首页访问失败 (HTTP $HTTP_CODE)"
fi

JS_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://192.168.202.8:8077/assets/index-LNyosLSB.js)
if [ "$JS_CODE" = "200" ]; then
    echo "✅ JS文件可访问 (HTTP $JS_CODE)"
else
    echo "❌ JS文件访问失败 (HTTP $JS_CODE)"
fi

# 3. 检查API
echo ""
echo "3️⃣ 检查API:"
API_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://192.168.202.8:8077/api/maps/)
if [ "$API_CODE" = "200" ]; then
    echo "✅ 地图API正常 (HTTP $API_CODE)"
    TOTAL=$(curl -s http://192.168.202.8:8077/api/maps/ | python3 -c "import sys, json; d=json.load(sys.stdin); print(d.get('total', 0))" 2>/dev/null || echo "解析失败")
    echo "   地图总数: $TOTAL"
else
    echo "❌ 地图API失败 (HTTP $API_CODE)"
fi

# 4. 比较本地和远程MD5
echo ""
echo "4️⃣ 比较本地和远程文件:"
LOCAL_MD5=$(md5sum /mnt/part2/map-V2/frontend/dist/assets/index-LNyosLSB.js 2>/dev/null | cut -d' ' -f1)
REMOTE_MD5=$(curl -s http://192.168.202.8:8077/assets/index-LNyosLSB.js | md5sum | cut -d' ' -f1)

if [ "$LOCAL_MD5" = "$REMOTE_MD5" ]; then
    echo "✅ 本地和远程MD5一致"
    echo "   MD5: $LOCAL_MD5"
else
    echo "❌ 本地和远程MD5不一致!"
    echo "   本地: $LOCAL_MD5"
    echo "   远程: $REMOTE_MD5"
fi

# 5. 检查HTML内容
echo ""
echo "5️⃣ 检查HTML内容:"
HTML=$(curl -s http://192.168.202.8:8077/)
if echo "$HTML" | grep -q "app-loading"; then
    echo "✅ HTML包含加载状态元素"
else
    echo "❌ HTML缺少加载状态元素"
fi

if echo "$HTML" | grep -q "index-LNyosLSB.js"; then
    echo "✅ HTML引用正确的JS文件"
else
    echo "❌ HTML没有引用正确的JS文件"
fi

echo ""
echo "================"
echo "诊断完成"

# 6. 提供建议
echo ""
echo "💡 建议:"
if [ "$LOCAL_MD5" != "$REMOTE_MD5" ]; then
    echo "❗ Docker volume中的文件不是最新的"
    echo "   请运行: sudo docker-compose restart frontend nginx"
fi
