"use client";
import {useAuth} from "@clerk/nextjs";
import {useCallback,useState} from "react";

export function requestMessage(status:number){
 if(status===401)return "Your session has expired. Sign in again.";
 if(status===403)return "Your account doesn’t have access to this action.";
 if(status===404)return "This item is unavailable or no longer exists.";
 if(status===429)return "Too many requests. Wait a minute and try again.";
 if(status===409)return "This record changed. Review the latest version before continuing.";
 if(status===422)return "Check the required fields and try again.";
 return "Couldn’t reach the service. Please try again.";
}
export function useWorkspaceApi(){
 const {getToken}=useAuth();
 const [problem,setProblem]=useState("");
 const authFetch=useCallback(async(url:string,init?:RequestInit)=>{
  try {
    const token=await getToken();
    if(!token){setProblem(requestMessage(401));return new Response(null,{status:401})}
    const headers=new Headers(init?.headers);
    headers.set("Authorization","Bearer "+token);
    if(init?.body&&!headers.has("Content-Type"))headers.set("Content-Type","application/json");
    const response=await fetch(url,{...init,headers,cache:"no-store"});
    if(!response.ok)setProblem(requestMessage(response.status));
    return response;
  }catch{setProblem(requestMessage(503));return new Response(null,{status:503})}
 },[getToken]);
 return {authFetch,problem,setProblem};
}
