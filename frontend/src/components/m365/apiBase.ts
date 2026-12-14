const configured=(import.meta.env.VITE_API_URL||'http://127.0.0.1:8000/api/v1').replace(/\/$/,'');
export const backendBase=configured.replace(/\/api\/v1$/,'');
export const api=(path:string)=>`${backendBase}${path.startsWith('/')?path:`/${path}`}`;
