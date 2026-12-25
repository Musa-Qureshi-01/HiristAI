"use client";
export function RequestNotice({message,dismiss}:{message:string;dismiss:()=>void}){
 if(!message)return null;
 return <div role="alert" className="flex items-center justify-between gap-3 rounded-xl bg-destructive-bg px-4 py-2 text-sm text-destructive">{message}<button className="font-semibold underline" onClick={dismiss}>Dismiss</button></div>
}
