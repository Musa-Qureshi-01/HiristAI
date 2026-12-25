import {describe,it,expect} from "vitest";
import {navigation,activeWorkspace,candidateReturn,workspaceLink,trackerLink,routes} from "../config/workspaces";
import {answerValue,reviewState} from "../features/applications/review";
import {trackerListUrl} from "../features/application-tracker/api/client";
import {responsesListUrl} from "../features/responses/api/client";

describe("Candidate navigation",()=>{
it("covers all destinations and highlights each of their URLs",()=>{
 expect(new Set(navigation.map(n=>n.id))).toEqual(new Set(Object.keys(routes)));
 for(const n of navigation){const u=new URL(n.href,"https://example.org");expect(activeWorkspace(u.pathname,u.searchParams.get("view")).id).toBe(n.id);expect(candidateReturn(n.href)).toBe(n.href)}
 expect(activeWorkspace(trackerLink("abc"),null).id).toBe("tracker");
});
it("retains encoded search and job context",()=>{
 expect(workspaceLink("matches",{q:"C++ & React",job:"abc"})).toBe("/jobs?view=matches&q=C%2B%2B+%26+React&job=abc");
 expect(candidateReturn("/tracker/abcd-1234?view=table")).toBe("/tracker/abcd-1234?view=table");
});
it.each(["https://example.org","//example.org/jobs","/\\example.org/jobs","/\n/example.org/jobs","/auth/login","/admin/companies","/not-found"])("falls back for invalid return %s",value=>expect(candidateReturn(value)).toBe(routes.dashboard));
it("sends both filters to the correct APIs",()=>{
 const tracker=new URL(trackerListUrl({q:"C++",stage:"REJECTED"}));
 expect(Object.fromEntries(tracker.searchParams)).toEqual({q:"C++",stage:"REJECTED"});
 expect(Object.fromEntries(new URL(responsesListUrl(true,"offer")).searchParams)).toEqual({needs_review:"true",category:"offer"})
})
});
describe("Application review",()=>{
 const q={id:"one",confirmed_answer:"yes",proposed_answer:"no"};
 it("keeps untouched answers and explicit empty edits",()=>{
 expect(answerValue(q,{})).toBe("yes");expect(answerValue(q,{one:""})).toBe("");expect(answerValue({...q,confirmed_answer:null},{})).toBe("no")
 });
 it("requires explicit declaration and prevents stale execution",()=>{
 expect(reviewState("AWAITING_APPROVAL",[q],{},false).canApprove).toBe(false);
 expect(reviewState("AWAITING_APPROVAL",[q],{},true).canApprove).toBe(true);
 expect(reviewState("APPROVED",[q],{},false).canExecute).toBe(true);
 for(const status of ["AWAITING_APPROVAL","APPROVED","SUBMITTED","SUBMISSION_UNCERTAIN"]){
 expect(reviewState(status,[q],{one:"new"},true)).toEqual({changed:true,canApprove:false,canExecute:false})
 }
 expect(reviewState("SUBMISSION_UNCERTAIN",[q],{},true).canExecute).toBe(false)
 })
})
