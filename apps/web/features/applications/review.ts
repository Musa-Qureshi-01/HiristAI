import type {ApplicationQuestion} from "./types";
type Question=Pick<ApplicationQuestion,"id"|"confirmed_answer"|"proposed_answer">;
type Answers=Record<string,string>;
export function answerValue(q:Question,edits:Answers){return edits[q.id]??q.confirmed_answer??q.proposed_answer??""}
export function reviewState(status:string,questions:Question[],edits:Answers,declared:boolean){
 const changed=questions.some(q=>answerValue(q,edits)!==answerValue(q,{}))
 return {changed,canApprove:status==="AWAITING_APPROVAL"&&declared&&!changed,canExecute:status==="APPROVED"&&!changed}
}
