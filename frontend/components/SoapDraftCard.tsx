import { SECTION_LABEL, SectionChip } from "@/components/TranscriptView";
import { Card } from "@/components/ui/card";
import type { Section, SoapResult } from "@/lib/api";

/** The soapnote service's SOAP draft, shown for reference next to the extracted items. */
export function SoapDraftCard({ soap }: { soap: SoapResult }) {
  const sections: Section[] = ["S", "O", "A", "P"];
  return (
    <Card data-testid="soap-draft">
      <div className="mb-1 text-[13px] font-semibold text-mute">SOAP DRAFT</div>
      <div className="mb-2 text-xs text-mute">
        Routed by the {soap.router} router
        {soap.settings.alpha !== null && ` (α ${soap.settings.alpha}, μ ${soap.settings.mu ?? "n/a"})`}, text by
        FLAN-T5 from the soapnote service, {soap.source}. It can contain errors and is for reference only. The
        plan items come from exact transcript quotes, not from this draft.
      </div>
      <div className="space-y-2">
        {sections.map((s) => (
          <div key={s} className="flex gap-2 text-[13.5px]">
            <SectionChip section={s} />
            <div>
              <div className="text-xs font-semibold text-mute">{SECTION_LABEL[s]}</div>
              <div>{soap.sections[s] || <span className="text-mute">Nothing routed here.</span>}</div>
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}
