import { AlertTriangle, BellRing, Info, Mail, MessageCircle, OctagonAlert } from "lucide-react";
import type { Alert } from "@/services/types";
import { cn } from "@/utils/cn";
import { relativeTime } from "@/utils/format";

const ICON = { info: Info, warning: AlertTriangle, critical: OctagonAlert };
const TONE = {
  info: "bg-ice-soft text-ice",
  warning: "bg-amber-soft text-amber",
  critical: "bg-ember-soft text-ember",
};

export function AlertRow({ alert, onToggleRead, compact = false }: { alert: Alert; onToggleRead?: () => void; compact?: boolean }) {
  const Icon = ICON[alert.severity] ?? BellRing;
  return (
    <div className={cn("relative flex gap-3 rounded-2xl p-3 transition-colors", !alert.is_read && "bg-surface-2/70")}>
      {!alert.is_read && <span className="absolute left-1 top-1/2 size-1.5 -translate-y-1/2 rounded-full bg-ember" aria-label="Unread" />}
      <span className={cn("grid size-9 shrink-0 place-items-center rounded-xl", TONE[alert.severity])}>
        <Icon className="size-4" aria-hidden />
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex items-start justify-between gap-2">
          <p className={cn("text-[14px] leading-snug text-ink", !alert.is_read && "font-medium")}>{alert.title}</p>
          <span className="shrink-0 font-mono text-[10px] text-faint">{relativeTime(alert.created_at)}</span>
        </div>
        {!compact && <p className="mt-1 text-[13px] leading-relaxed text-muted">{alert.message}</p>}
        {!compact && (
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <span className={cn("rounded-full px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider", TONE[alert.severity])}>{alert.severity}</span>
            {alert.channels.map((c) => {
              const [channel, status] = c.split(":");
              const ChannelIcon = channel === "email" ? Mail : MessageCircle;
              return (
                <span key={c} className="flex items-center gap-1 rounded-full border border-line px-2 py-0.5 text-[10px] text-faint" title={status === "logged" ? "No delivery provider configured in this environment — recorded only" : status}>
                  <ChannelIcon className="size-3" /> {channel} · {status}
                </span>
              );
            })}
            {onToggleRead && (
              <button onClick={onToggleRead} className="ml-auto text-[12px] text-muted hover:text-ink">
                Mark as {alert.is_read ? "unread" : "read"}
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
