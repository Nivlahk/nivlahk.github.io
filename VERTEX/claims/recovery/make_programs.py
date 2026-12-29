"""Writes the test programs: 24 patterns that make compilers emit indirect jumps or calls. Each has `long f(long a, long b)`."""
import os
HEAD = '#define N __attribute__((noinline))\ntypedef unsigned char u8; typedef long L;\n'
P = {}
def c(name, src): P[name + '.c'] = src
def cc(name, src): P[name + '.cc'] = src
cases = lambda n, f, start=0: '\n'.join(f'  case {start+k}: {f(k)}' for k in range(n))
c('01_dense_switch', 'L f(L a,L b){ switch((int)a){\n' + cases(8, lambda k: ['return b*3;','return b+a;','return b^91;','return b-7;','return b*b;','return b<<3;','return ~b;','return b%13;'][k]) + '\n default: return -1; } }')
c('02_fallthrough', 'L f(L a,L b){ L r=b; switch((int)a){\n' + cases(9, lambda k: f'r=r*{k+3}+{k}; ' + ('break;' if k % 3 == 2 else '')) + '\n default: r=5; } return r; }')
c('03_offset_range', 'L f(L a,L b){ a=a*7+80; switch((int)a){\n' + cases(60, lambda k: f'return b*{k+2}^{k*k};', 100) + '\n } return b; }')
c('04_holes', 'L f(L a,L b){ switch((int)a){ case 0: return b+1; case 1: return b*5; case 3: return b^3; case 4: return b-9; case 7: return b*b; case 9: return b/3; case 10: return b|64; case 12: return b&77; } return 0; }')
c('05_sparse', 'L f(L a,L b){ switch((int)(a*a*37)){ case 0: return b; case 37: return b+2; case 148: return b*7; case 333: return b^5; case 592: return b-1; case 925: return b*9; case 1332: return b/2; case 14800: return 4; } return -b; }')
c('06_multi_cluster', 'L f(L a,L b){ int x=(int)(a<8?a:a<20?a+92:a+980); switch(x){\n' + cases(8, lambda k: f'return b*{k+2}+{k};') + '\n' + cases(8, lambda k: f'return b^{k*11+1};', 100) + '\n' + cases(8, lambda k: f'return b-{k*k+3};', 1000) + '\n } return 77; }')
c('07_nested_switch', 'L f(L a,L b){ switch((int)a&7){\n' + cases(7, lambda k: f'return b+{k*5};' if k != 3 else 'switch((int)b){\n' + cases(7, lambda j: f'return a*{j+2}^{j};') + '\n default: return 9; }') + '\n } return b*2; }')
c('08_state_machine', 'L f(L a,L b){ int s=(int)a%6; L r=b; for(int n=0;n<40;n++){ switch(s){ case 0: r+=3; s=r&1?2:4; break; case 1: r^=0x55; s=3; break; case 2: r*=3; s=r&4?1:5; break; case 3: r-=n; s=0; break; case 4: r=(r>>1)+n; s=r&2?3:1; break; case 5: if(r>9000) return r; r+=n*n; s=4; break; default: return -2; } } return r; }')
c('09_byte_switch', 'L f(L a,L b){ u8 x=(u8)(a+250); switch(x){\n' + cases(7, lambda k: f'return b*{k+3};', 249) + '\n' + cases(6, lambda k: f'return b+{k*k+9};') + '\n } return 1; }')
c('10_no_default', 'L f(L a,L b){ int x=(int)(a%6); if(x<0)x=0; switch(x){\n' + cases(6, lambda k: f'return b*{k+3}+{k*k};') + '\n } __builtin_unreachable(); }')
c('11_two_switches', 'L f(L a,L b){ L r; switch((int)a){\n' + cases(6, lambda k: f'r=b*{k+2}; break;') + '\n default: r=b; } switch((int)b){\n' + cases(7, lambda k: f'r^=r<<{k+1}; break;') + '\n default: r+=11; } return r; }')
c('12_shared_cases', 'L f(L a,L b){ switch((int)a){ case 0: case 3: case 6: return b*3; case 1: case 4: return b+100; case 2: return b^7; case 5: case 7: case 9: return b-50; case 8: return b*b; } return 6; }')
c('13_negative_range', 'L f(L a,L b){ int x=(int)a-6; switch(x){\n' + cases(11, lambda k: f'return b*{k+2}-{k};', -5) + '\n } return -8; }')
c('14_large_switch', 'L f(L a,L b){ switch((int)(a*5+b%5)){\n' + cases(120, lambda k: f'return b*{k+7}^{k*3};') + '\n } return 123; }')
c('15_computed_goto', 'L f(L a,L b){ static void *const t[]={&&A,&&B,&&C,&&D}; goto *t[a&3]; A: return b+1; B: return b*2; C: return b^9; D: return b-4; }')
c('16_bytecode_loop', 'static const u8 code[4][12]={{0,1,2,3,1,0,2,4},{2,2,1,0,3,4},{1,1,1,3,2,0,0,4},{3,0,3,1,4}};\nL f(L a,L b){ static void *const t[]={&&I,&&M,&&X,&&S,&&E}; const u8*p=code[a&3]; L r=b; goto *t[*p++]; I: r+=7; goto *t[*p++]; M: r*=3; goto *t[*p++]; X: r^=r>>2; goto *t[*p++]; S: r-=5; goto *t[*p++]; E: return r; }')
c('17_offset_goto', 'L f(L a,L b){ static const int t[]={&&A-&&A,&&B-&&A,&&C-&&A,&&D-&&A,&&E-&&A}; if((unsigned long)a>4) return 3; goto *(&&A+t[a]); A: return b+1; B: return b*2; C: return b^9; D: return b-4; E: return b*b; }')
FN = 'static N L g0(L x){return x+3;} static N L g1(L x){return x*5;} static N L g2(L x){return x^21;} static N L g3(L x){return x-8;} static N L g4(L x){return x*x;}\n'
c('18_function_table', FN + 'typedef L(*F)(L); static const F t[]={g0,g1,g2,g3,g4};\nL f(L a,L b){ if((unsigned long)a>4) return -3; return t[a](b)+a; }')
c('19_table_tail_call', FN + 'typedef L(*F)(L); static const F t[]={g4,g2,g0,g1};\nL f(L a,L b){ return t[a&3](b); }')
c('20_struct_table', FN + 'typedef L(*F)(L); static const struct{int id; F go; L k;} t[]={{4,g0,1},{7,g1,2},{9,g2,3},{12,g3,4},{15,g4,5}};\nL f(L a,L b){ for(int i=0;i<5;i++) if(t[i].id==(int)a) return t[i].go(b)*t[i].k; return 2; }')
CL = 'struct B{ virtual L m(L x)const=0; virtual L n(L x)const{return x+1;} }; struct D1:B{ L m(L x)const override; }; struct D2:B{ L m(L x)const override; L n(L x)const override; }; struct D3:D1{ L m(L x)const override; };\nextern "C" void __cxa_pure_virtual(){ for(;;); }\nN L D1::m(L x)const{return x*3;} N L D2::m(L x)const{return x^40;} N L D2::n(L x)const{return x*9;} N L D3::m(L x)const{return x-6;}\nD1 o1; D2 o2; D3 o3; B*volatile objs[3]={&o1,&o2,&o3};\n'
cc('21_virtual_call', CL + 'extern "C" L f(L a,L b){ B*p=objs[(unsigned long)a%3]; return p->m(b)+1; }')
cc('22_virtual_loop', CL + 'extern "C" L f(L a,L b){ L r=b; for(L i=0;i<a%7;i++){ B*p=objs[(unsigned long)i%3]; r=p->n(r)^p->m(i); } return r; }')
cc('23_virtual_tail', CL + 'extern "C" L f(L a,L b){ B*p=objs[(unsigned long)a%3]; return p->m(b); }')
c('24_negative_control', FN + 'typedef L(*F)(L); volatile F slot; F pool[3]={g0,g1,g2};\nN void pick(L a){ slot = a&1 ? pool[a%3<0?0:a%3] : g3; }\nL f(L a,L b){ pick(a); F h=slot; return h(b)*2; }')
MAIN = '\n#include <stdio.h>\n%s\nint main(){ for(L a=-3;a<45;a++) for(int i=0;i<4;i++){ static const L B[]={0,3,6,1234}; printf("%%ld\\n", f(a,B[i])); } }\n'
if __name__ == '__main__':
    os.makedirs('programs', exist_ok=True)
    for n, s in P.items():
        open('programs/' + n, 'w').write(HEAD + s + MAIN % ('extern "C" L f(L,L);' if n.endswith('cc') else ''))
    print(len(P), 'programs')
