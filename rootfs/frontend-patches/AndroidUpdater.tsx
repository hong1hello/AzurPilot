/**
 * @fileoverview 手机端运行时（AP）的远程代码更新面板。
 *
 * 为什么放在更新器页：Android 宿主接管了运行时的整包更新，原生更新器在那种
 * 模式下只剩一句「由宿主管理」，远程控制端因此完全看不到运行时版本、也没法
 * 触发代码更新。这个面板通过 `android.updater.*` 命令直接驱动运行时的渠道
 * 热更，并在手机网络差时允许填一个已下载好的源码包直链（例如先在 PC 上用
 * 终端下载、再起内网 HTTP 服务），手机只从局域网拉。
 */

import { useCallback, useEffect, useState } from 'react'
import { Download, RefreshCw } from 'lucide-react'
import { api } from '../api/client'
import { useApp, useConnection } from '../app/context'

/**
 * 通过 `api` 发起一次 RPC。
 *
 * 两个坑都在这里：
 * 1. `api.request` 是**实例方法**，内部读 `this.socket` / `this.control`。
 *    不能写成 `const rpc = api.request` 再 `rpc(...)`——那样 `this` 是 undefined，
 *    会抛 `Cannot read properties of undefined (reading 'socket')`。
 *    必须以 `api.request(...)` 的形式调用，让接收者保持为 `api`。
 * 2. 它的签名受 `keyof Results & keyof Parameters` 约束，新命令不在那份类型表里，
 *    这里在类型层放宽，避免改上游 `types.ts`。
 */
const rpc = (method: string, params: unknown): Promise<unknown> =>
  api.request(method as never, params as never) as unknown as Promise<unknown>

/** `android.updater.status` 的返回结构。 */
interface AndroidUpdateState {
  enabled?: boolean
  localHead?: string | null
  upstreamHead?: string | null
  available?: boolean
  distReady?: boolean
  busy?: boolean
  phase?: string | null
  target?: string | null
  error?: string
  requiresRuntimeUpdate?: boolean
}

/** 阶段名 → 人读文案；未知阶段原样显示。 */
const PHASES: Record<string, string> = {
  git: '取源码',
  dist: '准备前端',
  manifest: '写清单',
  reload: '重启 WebUI',
  done: '已完成',
}

/**
 * 远程热更面板。
 *
 * @param props.note 宿主接管时更新器页原有的说明文案
 */
export function AndroidUpdater({ note }: { note?: string }) {
  const connection = useConnection()
  const { language } = useApp()
  const zh = !String(language).toLowerCase().startsWith('en')
  const [state, setState] = useState<AndroidUpdateState>()
  const [packageUrl, setPackageUrl] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [generation, setGeneration] = useState(0)

  const refresh = useCallback(() => setGeneration(value => value + 1), [])

  useEffect(() => {
    if (connection !== 'ready') return
    let active = true
    let timer: ReturnType<typeof setTimeout>
    async function poll() {
      try {
        const value = await rpc('android.updater.status', {}) as AndroidUpdateState
        if (active) {setState(value); setError('')}
      } catch (error) {
        if (active) setError((error as Error).message)
      }
      // 更新过程中 WebUI 会被重启，连接短暂断开，这里只是重试而不是终止。
      if (active) timer = setTimeout(poll, 3000)
    }
    void poll()
    return () => {active = false; clearTimeout(timer)}
  }, [connection, generation])

  async function apply() {
    setBusy(true); setError('')
    try {
      const params = packageUrl.trim() ? {packageUrl: packageUrl.trim()} : {}
      await rpc('android.updater.apply', params)
      setPackageUrl('')
      refresh()
    } catch (error) {
      setError((error as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const local = state?.localHead ?? ''
  const channel = state?.upstreamHead ?? ''
  const disabled = busy || connection !== 'ready' || state?.busy === true || state?.available !== true

  return <section className="panel config-group">
    <div className="panel-heading">
      <div><h2 role="heading" aria-level={2}>{zh ? '手机端代码更新' : 'On-device code update'}</h2></div>
      <ActionHint busy={state?.busy === true} zh={zh}/>
    </div>
    {note && <p className="panel-note">{note}</p>}
    {/* 错误必须独立于 state：命令未注册时 state 永远是 undefined，
        之前把错误放在 state 分支里，结果界面只会一直停在「读取状态…」。 */}
    {(error || state?.error) && <p role="alert" className="mismatch-note">{error || state?.error}</p>}
    {!state ? (!error && <p className="muted">{zh ? '读取状态…' : 'Reading status…'}</p>) : <>
      <p className="muted">
        {zh ? '本地提交' : 'Local'} <code>{local ? local.slice(0, 12) : '—'}</code>
        {' · '}
        {zh ? '渠道提交' : 'Channel'} <code>{channel ? channel.slice(0, 12) : '—'}</code>
      </p>
      {state.busy && <p className="muted">
        <RefreshCw size={14} className="spin"/>
        {' '}{zh ? '正在更新' : 'Updating'}
        {state.phase ? ` · ${PHASES[state.phase] ?? state.phase}` : ''}
      </p>}
      {!state.busy && state.available === false && <p className="muted">
        {zh ? '运行时已是最新，无需更新。' : 'The runtime is already up to date.'}
      </p>}
      <label className="panel-note" htmlFor="android-package-url">
        {zh ? '源码包直链（可选）' : 'Source archive URL (optional)'}
      </label>
      <input
        id="android-package-url"
        style={{width: '100%'}}
        type="url"
        inputMode="url"
        placeholder="http://192.168.1.10:8000/source-<commit>.tar.xz"
        value={packageUrl}
        disabled={busy || state.busy === true}
        onChange={event => setPackageUrl(event.target.value)}
      />
      <p className="panel-note">
        {zh
          ? '留空则从发布渠道下载；手机网络差时，可先在电脑上用终端下载同一个包，起一个内网 HTTP 直链填进来，手机只从局域网拉。包内容仍按渠道记录的 SHA-256 校验。'
          : 'Leave empty to download from the release channel. On a poor mobile link, download the same archive on a PC, serve it over LAN and paste the URL here; the archive is still verified against the channel SHA-256.'}
      </p>
      <div className="multi-options">
        <button className="button primary" disabled={disabled} onClick={() => void apply()}>
          <Download size={16}/>{zh ? '立即更新运行时' : 'Update runtime now'}
        </button>
        <button className="button secondary" disabled={busy} onClick={refresh}>
          <RefreshCw size={16}/>{zh ? '刷新状态' : 'Refresh'}
        </button>
      </div>
      <p className="panel-note">
        {zh
          ? '更新会替换运行时源码并重启 WebUI，页面会短暂断开后自动重连；失败时自动回滚到旧版本。'
          : 'The update replaces the runtime source tree and restarts the WebUI; the page reconnects by itself, and a failure rolls back to the previous version.'}
      </p>
    </>}
  </section>
}

/** 右上角状态提示。 */
function ActionHint({ busy, zh }: { busy: boolean; zh: boolean }) {
  if (busy) return <span className="update-available"><RefreshCw size={14} className="spin"/> {zh ? '更新中' : 'Updating'}</span>
  return null
}
