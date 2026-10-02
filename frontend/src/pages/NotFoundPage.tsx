import { ArrowLeft } from "lucide-react";
import { ButtonLink } from "@/components/ui/Button";
import { homePathFor, useAuth } from "@/context/AuthContext";

export default function NotFoundPage() {
  const { user } = useAuth();
  return (
    <div className="relative grid min-h-dvh place-items-center px-6">
      <div className="graph-paper graph-fade pointer-events-none absolute inset-0" aria-hidden />
      <div className="relative text-center">
        <p className="eyebrow mb-4">Error 404</p>
        <h1 className="display text-[64px] leading-none text-ink sm:text-[96px]">
          Off the <em className="highlight">chart</em>.
        </h1>
        <p className="mx-auto mt-5 max-w-md text-muted">This page doesn't exist — even the model couldn't predict this one.</p>
        <ButtonLink to={user ? homePathFor(user) : "/"} className="mt-8" icon={<ArrowLeft className="size-4" />}>
          Back to safety
        </ButtonLink>
      </div>
    </div>
  );
}
