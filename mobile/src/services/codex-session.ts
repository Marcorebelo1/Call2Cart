import { AgentApiError, backendAddress, cancelCodexSession, createCodexSession, decideCodexApproval, getCodexSession,
  type CartApproval, type CodexOperation, type CodexProgress } from '@/services/agent-api';
import type { ActiveSession, Activity, SessionSummary } from '@/services/session-history';

export type QueryState =
  | { status: 'idle' }
  | { status: 'processing'; request: string; sessionId?: string; operations: (Activity & { id?: string; status?: CodexOperation['status'] })[];
      reconnecting: boolean; cancelling: boolean; cancelBusy: boolean; notice: string;
      pendingApproval: CartApproval | null; decisionSending: boolean; decisionBlocked: boolean }
  | { status: 'completed'; request: string; answer: string; sessionId: string; operations: Activity[]; runId?: string }
  | { status: 'error' | 'cancelled'; request: string; message: string; sessionId?: string; operations?: Activity[]; runId?: string };

type Callbacks = {
  onChange: (state: QueryState) => void;
  onActive: (active: ActiveSession | null) => Promise<void>;
  onResult: (session: SessionSummary) => Promise<boolean>;
};

/** One foreground observer; Codex and all shopping decisions remain on the PC. */
export class CodexSession {
  active: ActiveSession | null;
  state: QueryState = { status: 'idle' };
  private token = '';
  private foreground = false;
  private disposed = false;
  private starting = false;
  private finishing = false;
  private cancelIntent = false;
  private cancelBusy = false;
  private deciding: string | null = null;
  private decided = new Set<string>();
  private timer?: ReturnType<typeof setTimeout>;
  private polling: AbortController | null = null;
  private mutations = new Set<AbortController>();
  private revision = 0;

  constructor(private callbacks: Callbacks, active: ActiveSession | null = null) {
    this.active = active && { ...active };
    this.cancelIntent = active?.cancelling === true;
    if (active) this.state = this.processing(active.request);
  }

  observe(callbacks: Callbacks) { this.callbacks = callbacks; }

  private processing(request: string): Extract<QueryState, { status: 'processing' }> {
    return { status: 'processing', request, sessionId: this.active?.id, operations: [], reconnecting: false,
      cancelling: this.cancelIntent, cancelBusy: this.cancelBusy, notice: '', pendingApproval: null,
      decisionSending: false, decisionBlocked: this.cancelIntent };
  }

  private emit(update: Partial<Extract<QueryState, { status: 'processing' }>> = {}) {
    if (this.state.status === 'processing') this.state = { ...this.state, ...update,
      decisionSending: this.deciding !== null, cancelBusy: this.cancelBusy,
      decisionBlocked: this.cancelIntent || !!this.deciding || !!(this.state.pendingApproval && this.decided.has(this.state.pendingApproval.id)) };
    if (!this.disposed) this.callbacks.onChange(this.state);
  }

  configure(token: string, foreground: boolean) {
    const changed = this.disposed || token.trim() !== this.token || foreground !== this.foreground;
    this.disposed = false;
    this.token = token.trim();
    this.foreground = foreground;
    if (!changed || this.disposed) return;
    clearTimeout(this.timer);
    this.polling?.abort();
    if (this.active && !this.token) this.emit({ notice: 'Introduz novamente o token nas Definições para consultar a sessão guardada.', reconnecting: true });
    if (!this.polling) this.schedule(0);
  }

  private schedule(delay = 2000) {
    clearTimeout(this.timer);
    if (this.active && this.token && this.foreground && !this.disposed && !this.finishing) {
      this.timer = setTimeout(() => { void this.refresh(); }, delay);
    }
  }

  private async apply(progress: CodexProgress) {
    if (!this.active || progress.id !== this.active.id || this.finishing || this.disposed) return;
    if (progress.session && ['completed', 'error', 'cancelled'].includes(progress.status)) {
      this.finishing = true;
      clearTimeout(this.timer);
      const session = progress.session;
      const saved = await this.callbacks.onResult(session);
      if (saved) await this.callbacks.onActive(null);
      this.active = null;
      const result = { request: session.request, sessionId: session.id, operations: session.operations, runId: progress.run_id };
      this.state = session.status === 'completed'
        ? { ...result, status: 'completed', answer: session.description }
        : { ...result, status: session.status, message: session.description };
      this.finishing = false;
      this.emit();
      return;
    }
    const previous = this.state.status === 'processing' ? this.state.pendingApproval : null;
    const expired = progress.approvals.some(a => a.status === 'expired' && a.id === previous?.id);
    const notice = expired ? 'A proposta expirou sem autorização. A execução continua.' :
      progress.pending_approval?.id !== previous?.id ? '' : this.state.status === 'processing' ? this.state.notice : '';
    this.emit({ operations: progress.operations, pendingApproval: progress.pending_approval,
      reconnecting: false, cancelling: this.cancelIntent || progress.status === 'cancelling',
      notice });
  }

  async refresh() {
    if (this.polling || this.deciding || this.cancelBusy || !this.active || !this.token || !this.foreground || this.disposed || this.finishing) return;
    const controller = this.polling = new AbortController();
    const current = this.active;
    const revision = this.revision;
    try {
      const progress = await getCodexSession(current.address, this.token, current.id, controller.signal);
      if (!controller.signal.aborted && revision === this.revision) {
        if (progress.pending_approval) this.decided.delete(progress.pending_approval.id);
        await this.apply(progress);
      }
    } catch (error) {
      if (controller.signal.aborted || this.disposed || revision !== this.revision) return;
      if (error instanceof AgentApiError && error.status === 404) {
        await this.callbacks.onActive(null);
        this.active = null;
        this.state = { status: 'error', request: current.request, sessionId: current.id,
          message: 'A sessão já não está disponível no PC. O resultado da execução é desconhecido; o pedido não foi reenviado.' };
        this.emit();
      } else this.emit({ reconnecting: true, notice: error instanceof AgentApiError ? error.message :
        'Sem ligação ao PC. A execução pode continuar; a tentar consultar novamente.' });
    } finally {
      if (this.polling === controller) this.polling = null;
      this.schedule();
    }
  }

  async start(address: string, token: string, request: string, model?: string) {
    if (this.active || this.starting || this.finishing || this.disposed) return;
    this.starting = true;
    this.cancelIntent = false;
    this.decided.clear();
    this.token = token.trim();
    this.state = this.processing(request.trim());
    this.emit();
    const controller = new AbortController();
    this.mutations.add(controller);
    try {
      const progress = await createCodexSession(address, token, request, controller.signal, model);
      if (controller.signal.aborted) return;
      this.active = { id: progress.id, address: backendAddress(address), request: request.trim(), cancelling: this.cancelIntent };
      await this.callbacks.onActive(this.active);
      this.emit({ sessionId: progress.id });
      await this.apply(progress);
      if (this.cancelIntent && this.active && !this.disposed) await this.cancel();
      this.schedule(0);
    } catch (error) {
      if (this.disposed || controller.signal.aborted) return;
      this.state = { status: 'error', request, message: error instanceof AgentApiError ? error.message : 'Não foi possível confirmar o início da sessão.' };
      this.emit();
    } finally {
      this.mutations.delete(controller);
      this.starting = false;
    }
  }

  async decide(approvalId: string, approved: boolean) {
    if (!this.active || this.state.status !== 'processing' || this.cancelIntent || this.deciding ||
        this.decided.has(approvalId) || this.state.pendingApproval?.id !== approvalId ||
        Date.parse(this.state.pendingApproval.expires_at) <= Date.now()) return;
    const active = this.active;
    this.deciding = approvalId;
    this.revision++;
    this.polling?.abort();
    this.emit({ notice: 'A enviar a decisão…' });
    const controller = new AbortController();
    this.mutations.add(controller);
    try {
      const progress = await decideCodexApproval(active.address, this.token, active.id, approvalId, approved, controller.signal);
      if (controller.signal.aborted) return;
      this.decided.add(approvalId);
      // A cancellation requested during this HTTP call always keeps approvals disabled.
      await this.apply(progress);
      this.emit({ notice: approved ? 'Operação autorizada. A aguardar execução e verificação.' : 'Operação rejeitada. A execução continua com os restantes artigos.' });
    } catch (error) {
      this.emit({ reconnecting: true, notice: error instanceof AgentApiError ? error.message :
        'Não foi possível confirmar a decisão. A consultar o estado antes de permitir outra tentativa.' });
      // Lock until an authoritative GET: never retry a POST automatically.
      this.decided.add(approvalId);
    } finally {
      this.deciding = null;
      this.mutations.delete(controller);
      this.emit();
      this.schedule(0);
    }
  }

  async cancel() {
    if (this.cancelBusy || this.disposed || this.state.status !== 'processing') return;
    this.cancelIntent = true;
    if (this.active) this.cancelBusy = true;
    this.revision++;
    this.polling?.abort();
    this.emit({ cancelling: true, notice: 'A pedir cancelamento ao PC…' });
    if (!this.active) return; // Creation is in flight; cancel the returned ID before following it.
    const active = this.active;
    active.cancelling = true;
    await this.callbacks.onActive(active);
    this.emit();
    const controller = new AbortController();
    this.mutations.add(controller);
    try {
      await this.apply(await cancelCodexSession(active.address, this.token, active.id, controller.signal));
    } catch {
      this.emit({ reconnecting: true, notice: 'Cancelamento ainda não confirmado. Podes voltar a pedir; a consultar o estado do PC.' });
    } finally {
      this.cancelBusy = false;
      this.mutations.delete(controller);
      this.emit();
      this.schedule(0);
    }
  }

  reset() {
    if (this.active || this.starting || this.finishing) return;
    this.state = { status: 'idle' };
    this.emit();
  }

  dispose() {
    this.disposed = true;
    clearTimeout(this.timer);
    this.polling?.abort();
    this.mutations.forEach(controller => controller.abort());
  }
}
