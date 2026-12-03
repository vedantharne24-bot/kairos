import { Building2, Users } from "lucide-react";
import { CollegeLinkForm, useCollegeStatus } from "@/components/college/College";
import { Card, CardHeader } from "@/components/ui/Card";
import { EmptyState, PageSkeleton } from "@/components/ui/States";
import { useAuth } from "@/context/AuthContext";

/**
 * Faculty without class access. With a college ERP connected, linking the staff record grants access
 * automatically from the college timetable (mentorships and courses taught) — no administrator needed.
 */
export function NoClassesYet() {
  const { user } = useAuth();
  const { data: college, isLoading } = useCollegeStatus();
  if (isLoading) return <PageSkeleton />;
  if (college?.enabled && !college.linked) {
    return (
      <Card className="mx-auto max-w-3xl">
        <CardHeader
          eyebrow={`${college.institution ?? "College"} ERP connected`}
          title={<span className="flex items-center gap-2"><Building2 className="size-5 text-signal-line" /> Link your staff record</span>}
          description="Kairos reads your timetable from the college system: the classes you mentor and the courses you teach appear here automatically, and stay in sync when the timetable changes."
        />
        <CollegeLinkForm role="faculty" defaultName={user?.full_name ?? ""} institution={college.institution} onLinked={() => undefined} />
      </Card>
    );
  }
  return (
    <EmptyState
      icon={<Users className="size-5" />}
      title="No classes assigned yet"
      description={
        college?.enabled
          ? "Your college timetable doesn't list a class or course for you this semester. Access appears here automatically when it does."
          : "An administrator links faculty to classes. Once you're assigned, class analytics appear here."
      }
    />
  );
}
