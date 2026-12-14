package com.azurpilot.ghio.proot

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * 验证热更收尾判定：跑完但版本没变必须算失败，而不是静默成功。
 *
 * Verifies the hot-update verdict: a run that ends without changing the installed
 * commit is a failure, not a silent success.
 */
class HotUpdateOutcomeTest {

    private val before = "a".repeat(40)
    private val target = "b".repeat(40)
    private val mirrorAdvanced = "c".repeat(40)

    @Test
    fun `runtime error wins over everything`() {
        val outcome = judgeHotUpdate(before, target, target, "源码包校验失败", busy = true)
        assertEquals(HotUpdateOutcome.Failed("源码包校验失败"), outcome)
    }

    @Test
    fun `busy means still running`() {
        val outcome = judgeHotUpdate(before, target, before, "", busy = true)
        assertEquals(HotUpdateOutcome.Pending, outcome)
    }

    @Test
    fun `installed commit equal to target is success`() {
        val outcome = judgeHotUpdate(before, target, target, "", busy = false)
        assertEquals(HotUpdateOutcome.Succeeded, outcome)
    }

    @Test
    fun `mirror advanced during fetch is still success`() {
        // 检查与拉取之间镜像前进，落地的是另一个更新的提交，清单是权威
        val outcome = judgeHotUpdate(before, target, mirrorAdvanced, "", busy = false)
        assertEquals(HotUpdateOutcome.Succeeded, outcome)
    }

    @Test
    fun `unchanged commit after finishing is a failure`() {
        val outcome = judgeHotUpdate(before, target, before, "", busy = false)
        assertTrue("必须判失败", outcome is HotUpdateOutcome.Failed)
        assertTrue((outcome as HotUpdateOutcome.Failed).message.contains("本地版本未改变"))
    }

    @Test
    fun `missing installed commit is a failure`() {
        val outcome = judgeHotUpdate(before, target, null, "", busy = false)
        assertTrue(outcome is HotUpdateOutcome.Failed)
    }

    @Test
    fun `first ever update without a previous head still requires a change`() {
        // 更新前读不到版本时，只能靠 target 命中判断
        assertEquals(
            HotUpdateOutcome.Succeeded,
            judgeHotUpdate(null, target, target, "", busy = false),
        )
        assertTrue(judgeHotUpdate(null, target, null, "", busy = false) is HotUpdateOutcome.Failed)
    }
}
