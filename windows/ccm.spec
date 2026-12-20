from pathlib import Path
import os

repo = Path(SPECPATH).parent
files = [(str(repo/'codex_ccm/usage.html'),'codex_ccm'),(str(Path(os.environ['CCM_BUILD'])/'tokens'),'tokens')]
a = Analysis([str(repo/'windows/entry.py')], pathex=[str(repo)], datas=files,
             hiddenimports=['codex_ccm.blocks','codex_ccm.panel','codex_ccm.planner','tiktoken_ext.openai_public','tiktoken_ext'],
             excludes=['tkinter','numpy','IPython','pytest','torch','pandas','matplotlib','PIL','scipy','boto3'])
pyz = PYZ(a.pure)
def program(name, console):
    return EXE(pyz,a.scripts,[],exclude_binaries=True,name=name,console=console,upx=False,
               icon=str(Path(os.environ['CCM_BUILD'])/'ccm.ico'))
gui=program('CCM',False)
cli=program('ccm-blocks',True)
dist=COLLECT(gui,cli,a.binaries,a.datas,upx=False,name='tools')
