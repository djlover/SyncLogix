"use strict";
const mqtt = require("mqtt");
const { randomUUID } = require("node:crypto");
module.exports = function(RED) {
  function Broker(config) {
    RED.nodes.createNode(this,config);
    const node=this;
    node.base=String(config.base||"synclogix").replace(/^\/+|\/+$/g,"");
    node.listeners=new Set();
    node.pending=new Map();
    node.online=false;
    node.ready=false;
    node.last=0;
    node.closing=false;
    const validBase=/^[A-Za-z0-9_-]+(?:\/[A-Za-z0-9_-]+)*$/.test(node.base);
    function notify(fill,text){for(const reader of node.listeners)reader.status({fill,shape:fill==="green"?"dot":"ring",text});}
    function failAll(code,message){for(const [id,p] of node.pending){node.pending.delete(id);clearTimeout(p.timer);p.finish({code,message});}}
    node.failAll=failAll;
    if(!validBase){node.error("Invalid SyncLogix base topic");return;}
    const url=String(config.url||"mqtt://core-mosquitto:1883");
    if(!/^mqtts?:\/\//.test(url)){node.error("Use mqtt:// or mqtts://");return;}
    let client;
    try{client=mqtt.connect(url,{clientId:"sl_nr_"+randomUUID().replace(/-/g,""),username:node.credentials?.username||undefined,password:node.credentials?.password||undefined,clean:true,keepalive:20,reconnectPeriod:3000,connectTimeout:10000,queueQoSZero:false,rejectUnauthorized:true});}catch(e){node.error("Invalid MQTT configuration");return;}
    node.client=client;
    function offline(text){node.ready=false;node.online=false;node.last=0;failAll("MQTT_OFFLINE",text);notify("red",text);}
    client.on("connect",()=>{
      node.ready=false;node.online=false;node.last=0;
      notify("yellow","Waiting for gateway");
      client.subscribe([node.base+"/response/+",node.base+"/status",node.base+"/diagnostics"],{qos:1},(err,granted)=>{
        if(err||!granted||granted.some(x=>x.qos>=128)){offline("MQTT subscription failed");return;}
        node.ready=true;
        if(!node.online)notify("yellow","Waiting for gateway");
      });
    });
    client.on("offline",()=>offline("MQTT offline"));
    client.on("close",()=>offline("MQTT disconnected"));
    client.on("error",()=>offline("MQTT error"));
    client.on("message",(topic,buf,packet)=>{
      if(buf.length>262144)return;
      if(topic===node.base+"/status"){
        const s=buf.toString();
        if(s==="offline"){node.online=false;node.last=0;failAll("GATEWAY_OFFLINE","SyncLogix offline");notify("red","SyncLogix offline");}
        else if(s==="online"&&!packet.retain){node.online=true;node.last=Date.now();notify("yellow","Gateway online; waiting read");}
        return;
      }
      let data;try{data=JSON.parse(buf.toString());}catch(e){return;}
      if(!data||typeof data!=="object")return;
      if(topic===node.base+"/diagnostics"){
        if(packet.retain||typeof data.version!=="string"||data.mqtt_connected!==true)return;
        const was=node.online;node.online=true;node.last=Date.now();
        if(!was)notify("yellow","Gateway online; waiting read");
        return;
      }
      if(packet.retain||typeof data.id!=="string"||topic!==node.base+"/response/"+data.id)return;
      const p=node.pending.get(data.id);if(!p)return;
      node.pending.delete(data.id);clearTimeout(p.timer);
      if(data.success!==true||data.quality!=="good"||data.tag!==p.tag||!Object.prototype.hasOwnProperty.call(data,"value"))p.finish({code:data.error?.code||"BAD_RESPONSE",message:data.error?.message||"Read failed"});
      else p.finish(null,data);
    });
    node.read=(owner,tag,timeout,finish)=>{
      if(node.closing||!client.connected||!node.ready||!node.online){finish({code:"OFFLINE",message:"Gateway not ready"});return;}
      if(node.pending.size>=32||Array.from(node.pending.values()).filter(p=>p.owner===owner).length>=16){finish({code:"QUEUE_FULL",message:"Pending limit reached"});return;}
      const id="nr_"+randomUUID().replace(/-/g,"");
      const timer=setTimeout(()=>{if(node.pending.delete(id))finish({code:"TIMEOUT",message:"SyncLogix timeout"});},timeout);
      node.pending.set(id,{owner,tag,timer,finish});
      client.publish(node.base+"/request/read",JSON.stringify({id,tag}),{qos:1,retain:false},err=>{
        if(err&&node.pending.delete(id)){clearTimeout(timer);finish({code:"MQTT_PUBLISH",message:"Publish failed"});}
      });
    };
    node.remove=owner=>{node.listeners.delete(owner);for(const [id,p] of node.pending)if(p.owner===owner){node.pending.delete(id);clearTimeout(p.timer);p.finish({code:"CLOSED",message:"Node redeployed"});}};
    const watch=setInterval(()=>{if(node.online&&Date.now()-node.last>35000){node.online=false;failAll("GATEWAY_STALE","Gateway heartbeat missing");notify("red","Gateway heartbeat missing");}},1000);
    node.on("close",(removed,done)=>{node.closing=true;clearInterval(watch);failAll("CLOSED","Broker closing");client.end(true,{},done);});
  }
  RED.nodes.registerType("synclogix-broker",Broker,{credentials:{username:{type:"text"},password:{type:"password"}}});
  function Read(config){
    RED.nodes.createNode(this,config);
    const node=this;
    const broker=RED.nodes.getNode(config.broker);
    const fixed=String(config.tag||"").trim();
    const timeout=Math.min(120000,Math.max(1000,Number(config.timeout)||15000));
    let closed=false;
    node.status({fill:"yellow",shape:"ring",text:"Waiting for gateway"});
    if(broker?.listeners)broker.listeners.add(node);
    if(!broker?.read)node.status({fill:"red",shape:"ring",text:"Configure MQTT broker"});
    node.on("input",(msg,send,done)=>{
      send=send||((m)=>node.send(m));
      const tag=fixed||(typeof msg.topic==="string"?msg.topic.trim():"");
      function finish(err,data){
        if(closed){if(done)done();return;}
        if(err){msg.payload=null;msg.synclogix={tag,success:false,quality:"bad",error:err};node.status({fill:"red",shape:"ring",text:String(err.message).slice(0,80)});send([null,msg]);}
        else{msg.payload=data.value;msg.synclogix={id:data.id,tag,datatype:data.type,success:true,quality:data.quality,duration_ms:data.duration_ms,timestamp:data.timestamp};node.status({fill:"green",shape:"dot",text:String(typeof data.value==="object"?JSON.stringify(data.value):data.value).slice(0,45)+" · "+(data.duration_ms??"?")+" ms"});send([msg,null]);}
        if(done)done();
      }
      if(!tag||tag.length>160){finish({code:"BAD_TAG",message:"Set TAG or msg.topic"});return;}
      if(!broker?.read){finish({code:"NO_BROKER",message:"Configure MQTT broker"});return;}
      node.status({fill:"yellow",shape:"ring",text:"Reading "+tag.slice(0,60)});
      broker.read(node,tag,timeout,finish);
    });
    node.on("close",(removed,done)=>{closed=true;if(broker?.remove)broker.remove(node);done();});
  }
  RED.nodes.registerType("synclogix-read",Read);
};
