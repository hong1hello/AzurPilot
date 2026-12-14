package com.azurpilot.ghio.proot

/**
 * 热更收尾判定结果
 *
 * 为什么需要它：热更结束只说明运行时不再 busy，并不等于新源码真的装上了。
 * 旧实现一看到 `busy == false` 就收工，于是「状态说 updated、实际还是旧版本」
 * 的假成功会被当成成功，用户只能靠翻日志发现。
 *
 * The verdict of a hot-update run.
 *
 * `busy == false` only means the runtime stopped working; it does not prove the
 * new source actually landed. The old code stopped at that point, so a run that
 * ended without changing the installed commit still looked successful.
 */
internal sealed interface HotUpdateOutcome {
    /** 仍在进行 / still running. */
    data object Pending : HotUpdateOutcome

    /** 已确认落盘 / the installed commit changed as expected. */
    data object Succeeded : HotUpdateOutcome

    /** 失败；消息可直接展示 / failed, with a user-facing message. */
    data class Failed(val message: String) : HotUpdateOutcome
}

/**
 * 根据更新前后的快照判断一次热更是否真的成功。
 *
 * 判定顺序与上游 `HotUpdateProgress` 一致：错误优先、busy 表示未结束、
 * 拿不到已安装版本视为失败；已安装提交等于目标提交、或与更新前不同都算成功
 * （镜像可能在检查与拉取之间前进，此时落地的是另一个更新的提交，仍应视为成功）。
 *
 * Decides whether a hot update actually landed.
 *
 * Mirrors upstream `HotUpdateProgress`: the runtime error wins, `busy` means it is
 * still running, and a missing installed commit is a failure. The update succeeded
 * when the installed commit equals the target, or when it simply differs from the
 * pre-update commit — a mirror may advance between the check and the fetch, and the
 * manifest is the authority in that case.
 *
 * @param beforeHead 更新前的本地提交 / installed commit before the update
 * @param targetHead 本次更新的目标提交 / the commit the update targeted
 * @param installedHead 收尾时上报的本地提交 / installed commit reported at the end
 * @param error 运行时上报的错误文本 / error text reported by the runtime
 * @param busy 运行时是否仍在更新 / whether the runtime is still updating
 * @return 判定结果 / the verdict
 */
internal fun judgeHotUpdate(
    beforeHead: String?,
    targetHead: String?,
    installedHead: String?,
    error: String,
    busy: Boolean,
): HotUpdateOutcome {
    if (error.isNotBlank()) return HotUpdateOutcome.Failed(error)
    if (busy) return HotUpdateOutcome.Pending
    val installed = installedHead?.takeIf { it.isNotBlank() }
        ?: return HotUpdateOutcome.Failed("运行环境未返回已安装版本，请检查更新日志")
    if (targetHead != null && installed == targetHead) return HotUpdateOutcome.Succeeded
    if (beforeHead != null && installed != beforeHead) return HotUpdateOutcome.Succeeded
    return HotUpdateOutcome.Failed("热更新已结束，但本地版本未改变，请检查更新日志")
}
