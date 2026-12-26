import re
import pytest
from libat.utils import wait
from TestSuites.fwcasesetup import class_setup_deardown
from libat.recording.alluring import writelog
from libat.configmgr.exlibrary import ExLibrary


class Test_CBB_CBG_SRS_MPLS_OAM_IPv4_LSP_63633_GN_0001(class_setup_deardown):
    """
    @srsid:66066a8e0a50a52e68ca3d22
    @pmsid:63633
    @srs一级规格: MPLS Features
    @srs二级规格: MPLS OAM
    @srs三级规格: 支持LSP的连通性检测
    @srs四级规格: MPLS Tracert
    @srs五级规格: IPv4 LSP
    @srs六级规格: 支持在MPLS标签栈中强制压入显式空标签，缺省不压入显式空标签
    @srs分类: 功能
    @bugid_市场故障遗漏闭环:
    @bugid_交付验收遗漏闭环:
    @用例包名称: RG-三层路由域-MPLS-OAM-GN-TP
    @用例编号: RG-CBB-CBG-三层路由域-MPLS-OAM-IPv4-LSP-63633-GN-0001
    @脚本序号:test_CBB_CBG_SRS_MPLS_OAM_IPv4_LSP_63633_GN_0001
    @用例名称: 验证MPLS Tracert在IPv4 LSP标签栈中强制压入显式空标签
    @测试步骤:
    1.初始化测试环境并确认MPLS LSP连通性检测环境就绪：确认DUT1与DUT2之间已建立MPLS LDP会话并成功建立IPv4 LSP，LSP状态可正常用于连通性检测
    2.执行缺省traceroute验证LSP连通且标签栈不压入显式空标签：在DUT1特权模式下，对目的FEC执行traceroute mpls ipv4 ipv4-address/mask命令（不带force-explicit-null参数）
    3.执行force-explicit-null traceroute验证标签栈强制压入显式空标签：在DUT1特权模式下，对同一目的FEC执行traceroute mpls ipv4 ipv4-address/mask force-explicit-null命令
    4.对比两种方式的输出标签栈确认显式空标签压入行为：比对步骤2与步骤3的traceroute输出标签栈字段
    5.清理测试配置并恢复环境：撤销本次MPLS Tracert连通性检测相关的测试环境配置，恢复设备到测试前状态
    @预期结果:
    1.DUT1与DUT2之间的MPLS LDP会话已建立，IPv4 LSP已成功建立且状态可用，DUT1可对目的FEC发起LSP连通性检测，命令无报错。
    2.traceroute mpls ipv4命令成功执行，输出显示MPLS LSP路径逐跳连通（输出标记含成功标识），标签栈中不出现显式空标签（label值为0），即缺省方式不压入显式空标签。
    3.traceroute mpls ipv4 force-explicit-null命令成功执行，输出显示MPLS LSP路径逐跳连通（输出标记含成功标识），且输出MPLS标签栈字段中强制压入显式空标签（label值为0），即force-explicit-null方式在标签栈中压入显式空标签。
    4.对比两者输出可见：缺省方式是输出标签栈中不压入显式空标签（不出现label 0），而force-explicit-null方式输出标签栈中强制压入显式空标签（出现label 0），且两种方式LSP路径连通性检测结果均正确，验证force-explicit-null参数在MPLS标签栈中强制压入显式空标签、缺省不压入显式空标签的行为生效。
    5.清理成功，在DUT1执行show running-config确认MPLS相关配置已清理，设备恢复测试前状态。
    @用例等级: L1
    @测试拓扑: vtop_2_1dut1_1dut2_1link(1-2rut1)
    @用例设计人: 林文华
    @脚本编写人: 江夏
    @维护历史:
    """

    def setup_class(self):
        self.tb, self.test_case = class_setup_deardown.class_setup("vtop_2_1dut1_1dut2_1link(1-2rut1)")

    def teardown_class(self):
        class_setup_deardown.teardown_class()

    def setup_method(self, method):
        try:
            class_setup_deardown().set_dut_port_ver()
        except Exception as e:
            raise AssertionError(e)

    def test_process(self, set_gl_result):
        # 定义接口IP地址与Loopback地址（目的FEC）变量（与用例${DUT1_IP_Addr1}/${DUT2_IP_Addr1}/${DUT2_LSP_FEC}对应）
        dut1_ip1 = "172.168.10.1"
        dut2_ip1 = "172.168.10.2"
        dut1_lsr_id = "1.1.1.1"
        dut2_lsr_id = "2.2.2.2"

        # 1. 初始化测试环境并确认MPLS LSP连通性检测环境就绪
        step_msg = "初始化测试环境并确认MPLS LSP连通性检测环境就绪"
        with self.test_case.casestep(step_msg) as step:
            with step.expect("DUT1与DUT2之间的MPLS LDP会话已建立，IPv4 LSP已成功建立且状态可用，DUT1可对目的FEC发起LSP连通性检测，命令无报错"):
                # 依据用例配置命令，在DUT1/DUT2上配置接口IP、ISIS、MPLS和LDP，建立端到端IPv4 LSP
                cmd_list_dut1 = [
                    "end",
                    "configure terminal",
                    "interface Loopback 0",
                    f"ip address {dut1_lsr_id} 255.255.255.255",
                    "ip router isis 1",
                    "no shutdown",
                    "exit",

                    "mpls ip",
                    "mpls router ldp",
                    "ldp router-id interface Loopback 0 force",
                    "exit",

                    "router isis 1",
                    "net 49.0001.0000.0000.0001.00",
                    "mpls ldp sync",
                    "exit",

                    f"interface {self.dut1_port1}",
                    "shutdown",
                    "no switchport",
                    f"ip address {dut1_ip1} 255.255.255.0",
                    "ip router isis 1",
                    "isis network point-to-point",
                    "mpls ip",
                    "label-switching",
                    "no shutdown",
                    "exit",
                    "end"
                ]
                cmd_list_dut2 = [
                    "end",
                    "configure terminal",
                    "interface Loopback 0",
                    f"ip address {dut2_lsr_id} 255.255.255.255",
                    "ip router isis 1",
                    "no shutdown",
                    "exit",

                    "mpls ip",
                    "mpls router ldp",
                    "ldp router-id interface Loopback 0 force",
                    "exit",

                    "router isis 1",
                    "net 49.0001.0000.0000.0002.00",
                    "mpls ldp sync",
                    "exit",

                    f"interface {self.dut2_port1}",
                    "shutdown",
                    "no switchport",
                    f"ip address {dut2_ip1} 255.255.255.0",
                    "ip router isis 1",
                    "isis network point-to-point",
                    "mpls ip",
                    "label-switching",
                    "no shutdown",
                    "exit",
                    "end"
                ]
                cmd_list = [cmd_list_dut1, cmd_list_dut2]
                result, err_msg = self.threadmgr.exec_cmd_thread([self.dut1, self.dut2], cmd_list, join=True)
                assert result, f"MPLS LSP连通性检测基础环境配置失败: {err_msg}"

                out = self.dut2.cmgr.command("en", "show mpls ldp discovery detail")
                writelog(f"[A] discovery detail:\n{out}")
                out = self.dut2.cmgr.command("en", "show ip ospf neighbor")
                writelog(f"[OSPF Detail]\n{out}")

                # 确认DUT1与DUT2的LDP邻居会话状态正常（Operational）
                show_cmd = "show mpls ldp neighbor"
                match_list = ["OPERATIONAL"]
                self.dut1.cmgr.check_show_list(show_cmd, match_list, expect='>=1', check_times=5, interval=3)
                self.dut2.cmgr.check_show_list(show_cmd, match_list, expect='>=1', check_times=5, interval=3)

                # 确认DUT1的MPLS转发表中存在指向DUT2 Loopback地址（目的FEC）的LSP条目（出标签非空）
                show_cmd = "show mpls forwarding-table"
                match_list = [re.escape(f"{dut2_lsr_id}/32")]
                self.dut1.cmgr.check_show_list(show_cmd, match_list, expect='>=1', check_times=10, interval=3)

                ping_output = self.dut1.cmgr.command("ping mpls ipv4 2.2.2.2/32", timeout=60)
                writelog(f"ping mpls ipv4 2.2.2.2/32 回显:\n{ping_output}")
                assert not re.search(r"error|Error|Invalid input|% ", ping_output), \
                    f"LSP 连通性检测命令存在报错：{ping_output}"

        # 2. 执行缺省traceroute验证LSP连通且标签栈不压入显式空标签
        tracert_default_out = ""
        step_msg = "执行缺省traceroute验证LSP连通且标签栈不压入显式空标签"
        with self.test_case.casestep(step_msg) as step:
            with step.expect("traceroute mpls ipv4命令成功执行，输出显示MPLS LSP路径逐跳连通（输出标记含成功标识），标签栈中不出现显式空标签（label值为0），即缺省方式不压入显式空标签"):
                tracert_cmd = f"traceroute mpls ipv4 {dut2_lsr_id}/32"
                tracert_default_out = self.dut1.cmgr.command(tracert_cmd, timeout=120)
                writelog(f"DUT1执行 {tracert_cmd} 输出:\n{tracert_default_out}")
                assert tracert_default_out, f"{tracert_cmd} 执行无输出"
                # 确认输出显示MPLS LSP路径逐跳连通（输出标记含成功标识）
                assert re.search(re.escape(dut2_lsr_id), tracert_default_out), \
                    f"{tracert_cmd} 输出未包含目的FEC {dut2_lsr_id}，当前输出：\n{tracert_default_out}"
                assert re.search(r"[!*]", tracert_default_out) or re.search(r"(?i)egress", tracert_default_out), \
                    f"{tracert_cmd} 输出未显示LSP路径连通成功标识，当前输出：\n{tracert_default_out}"
                # 确认标签栈中不出现显式空标签（label值为0），即缺省方式不压入显式空标签
                assert not re.search(r"Labels:\s*0(?:\s|\]|$)", tracert_default_out), \
                    f"{tracert_cmd} 缺省traceroute输出不应出现显式空标签(label 0)，当前输出：\n{tracert_default_out}"

        # 3. 执行force-explicit-null traceroute验证标签栈强制压入显式空标签
        tracert_force_out = ""
        step_msg = "执行force-explicit-null traceroute验证标签栈强制压入显式空标签"
        with self.test_case.casestep(step_msg) as step:
            with step.expect("traceroute mpls ipv4 force-explicit-null命令成功执行，输出显示MPLS LSP路径逐跳连通（输出标记含成功标识），且输出MPLS标签栈字段中强制压入显式空标签（label值为0），即force-explicit-null方式在标签栈中压入显式空标签"):
                tracert_cmd = f"traceroute mpls ipv4 {dut2_lsr_id}/32 force-explicit-null"
                tracert_force_out = self.dut1.cmgr.command(tracert_cmd, timeout=120)
                writelog(f"DUT1执行 {tracert_cmd} 输出:\n{tracert_force_out}")
                assert tracert_force_out, f"{tracert_cmd} 执行无输出"
                # 确认输出显示MPLS LSP路径逐跳连通（输出标记含成功标识）
                assert re.search(re.escape(dut2_lsr_id), tracert_force_out), \
                    f"{tracert_cmd} 输出未包含目的FEC {dut2_lsr_id}，当前输出：\n{tracert_force_out}"
                assert re.search(r"[!*]", tracert_force_out) or re.search(r"(?i)egress", tracert_force_out), \
                    f"{tracert_cmd} 输出未显示LSP路径连通成功标识，当前输出：\n{tracert_force_out}"
                # 确认输出MPLS标签栈字段中强制压入显式空标签（label值为0）
                assert re.search(r"Labels:\s*(?:explicit-null|0)\b", tracert_force_out), \
                    f"{tracert_cmd} 应输出显式空标签(explicit-null/0)，当前输出：\n{tracert_force_out}"

        # 4. 对比两种方式的输出标签栈确认显式空标签压入行为
        step_msg = "对比两种方式的输出标签栈确认显式空标签压入行为"
        with self.test_case.casestep(step_msg) as step:
            with step.expect("对比两者输出可见：缺省方式是输出标签栈中不压入显式空标签（不出现label 0），而force-explicit-null方式输出标签栈中强制压入显式空标签（出现label 0），且两种方式LSP路径连通性检测结果均正确，验证force-explicit-null参数在MPLS标签栈中强制压入显式空标签、缺省不压入显式空标签的行为生效"):
                writelog(f"对比分析，缺省traceroute输出:\n{tracert_default_out}\nforce-explicit-null traceroute输出:\n{tracert_force_out}")
                # 一致的判定正则：文本 explicit-null 或数字 0
                exp_null = r"\[Labels:\s*(?:explicit-null|0)\b"
                # 两种方式均应成功跟踪到目的FEC
                assert re.search(re.escape(dut2_lsr_id), tracert_default_out) and re.search(re.escape(dut2_lsr_id), tracert_force_out), \
                    "缺省与force-explicit-null两种方式的traceroute输出均应包含目的FEC"
                # 缺省方式标签栈中不出现label 0（不压入显式空标签）
                assert not re.search(exp_null, tracert_default_out), \
                    f"缺省traceroute输出不应出现显式空标签(explicit-null/0),当前输出:\n{tracert_default_out}"
                # force-explicit-null方式标签栈中出现label 0（强制压入显式空标签）
                assert re.search(exp_null, tracert_force_out), \
                    f"force-explicit-null traceroute输出应出现显式空标签(explicit-null/0),当前输出:\n{tracert_force_out}"
                # 两种方式输出标签栈存在差异
                assert tracert_default_out != tracert_force_out, \
                    "缺省与force-explicit-null两种方式的traceroute输出标签栈应存在差异"

        # 5. 清理测试配置并恢复环境
        step_msg = "清理测试配置并恢复环境"
        with self.test_case.casestep(step_msg) as step:
            with step.expect("清理成功，在DUT1执行show running-config确认MPLS相关配置已清理，设备恢复测试前状态"):
                cmd_list_dut1 = [
                    "end",
                    "configure terminal",
                    "router isis 1",
                    "no mpls ldp sync",
                    "exit",

                    "no mpls router ldp",
                    "no mpls ip",

                    f"interface {self.dut1_port1}",
                    "no mpls ip",
                    "no label-switching",
                    "exit",
                    "end"
                ]
                cmd_list_dut2 = [
                    "end",
                    "configure terminal",
                    "router isis 1",
                    "no mpls ldp sync",
                    "exit",

                    "no mpls router ldp",
                    "no mpls ip",

                    f"interface {self.dut2_port1}",
                    "no mpls ip",
                    "no label-switching",
                    "exit",
                    "end"
                ]
                cmd_list = [cmd_list_dut1, cmd_list_dut2]
                result, err_msg = self.threadmgr.exec_cmd_thread([self.dut1, self.dut2], cmd_list, join=True)
                assert result, f"配置清理失败: {err_msg}"

                # 确认 DUT1 的 MPLS 相关配置已清理
                show_out1 = self.dut1.cmgr.command("show running-config", timeout=40)
                writelog(f"DUT1 show running-config(mpls/ldp) 输出:\n{show_out1}")
                assert not re.search(r"(?i)mpls", show_out1) and not re.search(r"(?i)ldp", show_out1), \
                    f"DUT1 清理后仍存在 MPLS/LDP 相关配置，当前输出：\n{show_out1}..."

                # 确认 DUT2 的 MPLS 相关配置已清理
                show_out2 = self.dut2.cmgr.command("show running-config", timeout=40)
                writelog(f"DUT2 show running-config(mpls/ldp) 输出:\n{show_out2}")
                assert not re.search(r"(?i)mpls", show_out2) and not re.search(r"(?i)ldp", show_out2), \
                    f"DUT2 清理后仍存在 MPLS/LDP 相关配置，当前输出：\n{show_out2}..."

    def teardown_method(self):
        step_msg = "恢复配置"
        with self.test_case.casestep(step_msg) as step:
            with step.expect("配置清除成功"):
                cmd_list_dut1 = [
                    "end",
                    "configure terminal",

                    f"interface {self.dut1_port1}",
                    "no mpls ip",
                    "no label-switching",
                    "no ip router isis 1",
                    "no isis network point-to-point",
                    "no ip address",
                    "switchport",
                    "shutdown",
                    "exit",

                    "interface loopback 0",
                    "no ip router isis 1",
                    "no ip address",
                    "exit",
                    "no interface loopback 0",

                    "router isis 1",
                    "no mpls ldp sync",
                    "exit",
                    "no router isis 1",

                    "no mpls router ldp",
                    "no mpls ip",
                    "end"

                ]
                cmd_list_dut2 = [
                    "end",
                    "configure terminal",

                    f"interface {self.dut2_port1}",
                    "no mpls ip",
                    "no label-switching",
                    "no ip router isis 1",
                    "no isis network point-to-point",
                    "no ip address",
                    "switchport",
                    "shutdown",
                    "exit",

                    "interface loopback 0",
                    "no ip router isis 1",
                    "no ip address",
                    "exit",
                    "no interface loopback 0",

                    "router isis 1",
                    "no mpls ldp sync",
                    "exit",
                    "no router isis 1",

                    "no mpls router ldp",
                    "no mpls ip",
                    "end"
                ]
                cmd_list = [cmd_list_dut1, cmd_list_dut2]
                result, err_msg = self.threadmgr.exec_cmd_thread([self.dut1, self.dut2], cmd_list, join=True)
                assert result, f"恢复配置失败: {err_msg}"
        writelog('===========================结束执行 teardown_method===========================')

    def _on_error(self):  # 当遇到用例执行错误，跳到此处打印一些定位信息，便于日志分析
        writelog("==========用例 错误处理 开始===========")
        # 打印DUT1/DUT2关键状态信息，便于失败定位
        for dut in (self.dut1, self.dut2):
            writelog(f"=========={dut.name} 状态信息开始===========")
            for cmd in ("show mpls ldp neighbor", "show mpls forwarding-table", "show ip ospf neighbor",
                        "show running-config | include mpls|ldp|router ospf"):
                try:
                    out = dut.cmgr.command(cmd, timeout=30)
                    writelog(f"--- {dut.name} 执行 {cmd} 输出:\n{out}")
                except Exception as e:
                    writelog(f"--- {dut.name} 执行 {cmd} 异常: {e}")
            writelog(f"=========={dut.name} 状态信息结束===========")
        writelog("==========用例 错误处理 结束===========")