import { TrackerDetailWorkspace } from "@/features/application-tracker/components/tracker-detail-workspace";

export default async function TrackerDetailWorkspacePage({params}:{params:Promise<{id:string}>}){
 return <TrackerDetailWorkspace trackingId={(await params).id}/>;
}
