# QFNULibraryBook

曲阜师范大学图书馆预约程序

## 项目状态

此前因统一身份认证增加滑块验证导致登录失效的问题已修复。当前版本已接入滑块验证流程，CAS 登录和 Bearer Token 交换已验证通过，三种预约模式、签到和签退均通过离线回归测试。实际使用时仍需遵守图书馆相关规定。

## 项目简介

本项目是一个用于曲阜师范大学图书馆座位预约的自动化脚本，旨在为有学习需求的同学提供便捷的预约方式，帮助大家更高效地利用学习资源。

## 免责声明和使用声明

本脚本仅供学习使用，使用本脚本预约图书馆座位后，请合理、有效地利用座位时间进行学习，以免占用其他有需求同学的学习资源。

**注意事项：**

1. 使用本脚本预约座位后，请按时前往图书馆学习。不得恶意占用座位或空占资源。
2. 本项目不对因违规使用或不当操作而导致的任何后果承担责任。
3. 请自觉遵守图书馆的相关规定，合理使用学习资源，共同维护良好的学习环境。

本项目为公益性质，任何滥用行为与开发者无关。开发者保留在必要时对项目进行调整或关闭的权利。

## 功能特点

- **多种预约模式**：提供三种预约模式，满足不同需求
- **滑块登录适配**：自动完成统一身份认证的滑块验证并获取图书馆授权
- **自动签到签退**：支持自动签到和签退功能
- **多渠道通知**：支持钉钉、Telegram、Bark、Anpush等通知方式
- **Docker部署**：提供Docker容器化部署方案，方便快捷

## 快速启动

### 前提条件

- Python 3.10+（推荐使用 Python 3.12）
- 运行环境：Windows 10、Ubuntu 20.04、MacOS 12.0+ 或 Docker环境

### 安装依赖

```bash
pip install -r py/requirements.txt
```

### 配置程序

打开 `py/config.yml` 设置预约日期、自习室、座位范围和通知方式。不要在受版本控制的配置文件中填写账号密码。

在 `py/` 目录创建本地私有配置文件 `py/config.local.yml`（该文件已被 Git 忽略）：

```yaml
USERNAME: "你的学号"
PASSWORD: "你的密码"
```

也可以通过环境变量 `QFNU_USER`、`QFNU_PASS` 提供账号密码。配置优先级为：

```text
环境变量 > py/config.local.yml > py/config.yml
```

主要配置项：

1. `DATE`：预约日期，可选 `today` 或 `tomorrow`，默认 `tomorrow`
2. `CLASSROOMS_NAME`：目标自习室
3. `SEAT_ID`：座位编号范围
4. `PUSH_METHOD`：通知方式，可选值：`TG`、`ANPUSH`、`BARK`、`DD`
5. 对应通知方式的相关配置

### 程序介绍

- `py/get_seat_tomorrow_mode_1.py`：预约模式 1，仅适用于西校区图书馆的三个自习室，优选了有插座的位置。
- `py/get_seat_tomorrow_mode_2.py`：预约模式 2，指定模式，需要预先根据 `json/seat_info` 中各个自习室的真实位置（`name`）获取座位代号（`id`）。
- `py/get_seat_tomorrow_mode_3.py`：预约模式 3，默认模式，全随机预约。
- `py/sign_out.py`：签退程序，签退图书馆。
- `py/check_in.py`：签到程序，签到图书馆。该功能属于**违规操作**，请务必**谨慎使用**。

三个预约脚本会根据 `DATE` 选择今天或明天，并在预约开放前自动等待。

### 运行方式

#### 直接运行

```bash
# 运行预约模式1
python py/get_seat_tomorrow_mode_1.py

# 运行预约模式2
python py/get_seat_tomorrow_mode_2.py

# 运行预约模式3
python py/get_seat_tomorrow_mode_3.py

# 运行签到
python py/check_in.py

# 运行签退
python py/sign_out.py
```

#### Docker运行

详细的Docker部署指南请参考 [DEPLOY.md](DEPLOY.md) 文件。

## 与原作者的区别

二次开发者对原作者的程序进行了以下修改：

- 分离了预约模式 1、2、3，并分别进行了部分重构。
- 预约日期由 `DATE` 配置，支持 `today` 和 `tomorrow`，默认预约明天。
- 删除了重新预约功能（原模式 5）
- 增加了钉钉机器人通知功能，可在配置文件中配置。
- 增加了签到功能，感谢开发者 [@nakaii-002](https://github.com/nakaii-002) 的贡献。
- 增加了Docker部署支持，方便在不同环境中运行。
- 增加了统一身份认证滑块验证支持，并将账号凭据与受版本控制的配置文件分离。

以上被删除的功能如有需要，可以自行前往`old_py`目录下查看。

## 其他版本

基于此项目优化后的版本：

在根目录的 v3.1 目录下，感谢 https://github.com/CunchuanHuang 提供的优化版本。增加了西区二楼的，把一些数据存储格式也改了一些，config 文件中设置选座的格式也稍有调整。

## 贡献者

- [@W1ndys](https://github.com/W1ndys)：二次开发者
- [@sakurasep](https://github.com/sakurasep)：原作者
- [@nakaii-002](https://github.com/nakaii-002)：签到功能贡献者，获取身份验证 Auth_Token 的实现，自动获取 token 的实现
- [@a6b6c6d6](https://github.com/a6b6c6d6)：滑块验证登录适配

## 开源许可协议

本项目是由 [W1ndys](https://github.com/W1ndys) 基于 [上杉九月](https://github.com/sakurasep) 的 开源项目 [qfnuLibraryBook](https://github.com/sakurasep/qfnuLibraryBook) 二次开发，使用 CC BY-NC 4.0 协议进行授权，拷贝、分享或基于此进行创作时请遵守协议内容：

```
Attribution-NonCommercial 4.0 International (CC BY-NC 4.0)

This is a human-readable summary of (and not a substitute for) the license. You are free to:

Share — copy and redistribute the material in any medium or format
Adapt — remix, transform, and build upon the material

The licensor cannot revoke these freedoms as long as you follow the license terms.
Under the following terms:

Attribution — You must give appropriate credit, provide a link to the license, and indicate if changes were made. You may do so in any reasonable manner, but not in any way that suggests the licensor endorses you or your use.

NonCommercial — You may not use the material for commercial purposes.

No additional restrictions — You may not apply legal terms or technological measures that legally restrict others from doing anything the license permits.

Notices:

You do not have to comply with the license for elements of the material in the public domain or where your use is permitted by an applicable exception or limitation.
No warranties are given. The license may not give you all of the permissions necessary for your intended use. For example, other rights such as publicity, privacy, or moral rights may limit how you use the material.
```
