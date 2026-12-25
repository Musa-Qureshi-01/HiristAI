import {ClerkProvider} from "@clerk/nextjs";
import {auth} from "@clerk/nextjs/server";
import {redirect} from "next/navigation";
import {CandidateShell} from "@/components/candidate-nav";
import "@/styles/workspace.css";

export const dynamic="force-dynamic";
export default async function CandidateLayout({children}:{children:React.ReactNode}){
 const {userId}=await auth();
 if(!userId) redirect("/auth/login");
 return <ClerkProvider afterSignOutUrl="/"><CandidateShell>{children}</CandidateShell></ClerkProvider>
}
