# Proposal

## Why

全科得分率固定0至100且绘图区较矮，多个科目的趋势挤在一起。根据用户要求缩放纵轴，提高曲线可读性。

## What Changes

- 全科纵轴按当前有效得分率范围自动缩放并留上下边距，标题明确标注范围。
- 增加全科绘图高度；单科仍保留零起点及该科满分。
- 真实零分和满分不能被截掉，悬停与键盘查看仍显示真实分数。

## Capabilities

### New Capabilities

- `grade-chart-scale`：全科分析按数据范围缩放纵轴。

### Modified Capabilities

无。

## Impact

仅成绩展示脚本、相关浏览器用例与说明，不改分数、统计、API、数据结构及权限。
