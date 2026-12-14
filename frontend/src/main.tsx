import React from 'react';
import {createRoot} from 'react-dom/client';
import CloudOptShell from './components/azure/CloudOptShell';
import './style.css';
class Boundary extends React.Component<React.PropsWithChildren, {bad:boolean}>{state={bad:false};static getDerivedStateFromError(){return {bad:true}}render(){return this.state.bad?<div className="fatal"><h1>CloudOpt could not display this page</h1><p>The session remains safe. Reload to try again.</p><button onClick={()=>location.reload()}>Reload</button></div>:this.props.children}}
createRoot(document.getElementById('root')!).render(<Boundary><CloudOptShell/></Boundary>);
