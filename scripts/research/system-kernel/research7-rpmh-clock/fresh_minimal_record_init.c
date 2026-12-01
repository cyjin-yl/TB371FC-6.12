/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Independent diagnostic PID1 for the source02/kernel02 generation.
 * No libc, shell, policy load, network, block image or private key is used.
 * This proves only explicit kernel/module checks in the selected virtual
 * machine. It does not inherit Fedora, SELinux or tablet acceptance.
 */
typedef unsigned char u8;
typedef unsigned int u32;
typedef unsigned long u64;
typedef unsigned long usize;
_Static_assert(sizeof(u32) == 4 && sizeof(u64) == 8, "AArch64 LP64 required");

struct payload_row { const char *path; u64 bytes; const char *sha256; };
#include "fresh_minimal_payloads.h"

static long syscall6(long nr, long a, long b, long c, long d, long e, long f)
{
    register long x0 __asm__("x0") = a;
    register long x1 __asm__("x1") = b;
    register long x2 __asm__("x2") = c;
    register long x3 __asm__("x3") = d;
    register long x4 __asm__("x4") = e;
    register long x5 __asm__("x5") = f;
    register long x8 __asm__("x8") = nr;
    __asm__ volatile("svc 0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x3),
                     "r"(x4), "r"(x5), "r"(x8) : "memory", "cc");
    return x0;
}
#define S0(n) syscall6((n),0,0,0,0,0,0)
#define S1(n,a) syscall6((n),(long)(a),0,0,0,0,0)
#define S2(n,a,b) syscall6((n),(long)(a),(long)(b),0,0,0,0)
#define S3(n,a,b,c) syscall6((n),(long)(a),(long)(b),(long)(c),0,0,0)
#define S4(n,a,b,c,d) syscall6((n),(long)(a),(long)(b),(long)(c),(long)(d),0,0)
#define S5(n,a,b,c,d,e) syscall6((n),(long)(a),(long)(b),(long)(c),(long)(d),(long)(e),0)

void *memset(void *p, int value, usize n)
{
    u8 *out = p;
    while (n--) *out++ = (u8)value;
    return p;
}
void *memcpy(void *dst, const void *src, usize n)
{
    u8 *out = dst;
    const u8 *in = src;
    while (n--) *out++ = *in++;
    return dst;
}
static usize length(const char *s)
{
    usize n = 0;
    while (s[n]) ++n;
    return n;
}
static int equal(const char *a, const char *b)
{
    while (*a && *a == *b) { ++a; ++b; }
    return *a == *b;
}
static int bytes_equal(const void *a, const void *b, usize n)
{
    const u8 *x = a, *y = b;
    u8 diff = 0;
    while (n--) diff |= *x++ ^ *y++;
    return diff == 0;
}

struct sha256 {
    u32 h[8];
    u8 block[64];
    u64 bytes;
    usize used;
};
static const u32 round_constants[64] = {
    0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
    0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
    0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
    0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
    0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
    0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
    0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
    0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2
};
static u32 rotate(u32 x, unsigned n) { return (x >> n) | (x << (32 - n)); }
static void sha_block(struct sha256 *ctx)
{
    u32 w[64], a,b,c,d,e,f,g,h;
    for (unsigned i=0; i<16; ++i) {
        const u8 *p=ctx->block+4*i;
        w[i]=((u32)p[0]<<24)|((u32)p[1]<<16)|((u32)p[2]<<8)|p[3];
    }
    for (unsigned i=16; i<64; ++i) {
        u32 x=w[i-15], y=w[i-2];
        w[i]=w[i-16]+(rotate(x,7)^rotate(x,18)^(x>>3))+w[i-7]+(rotate(y,17)^rotate(y,19)^(y>>10));
    }
    a=ctx->h[0]; b=ctx->h[1]; c=ctx->h[2]; d=ctx->h[3];
    e=ctx->h[4]; f=ctx->h[5]; g=ctx->h[6]; h=ctx->h[7];
    for (unsigned i=0; i<64; ++i) {
        u32 t1=h+(rotate(e,6)^rotate(e,11)^rotate(e,25))+((e&f)^((~e)&g))+round_constants[i]+w[i];
        u32 t2=(rotate(a,2)^rotate(a,13)^rotate(a,22))+((a&b)^(a&c)^(b&c));
        h=g; g=f; f=e; e=d+t1; d=c; c=b; b=a; a=t1+t2;
    }
    ctx->h[0]+=a;ctx->h[1]+=b;ctx->h[2]+=c;ctx->h[3]+=d;
    ctx->h[4]+=e;ctx->h[5]+=f;ctx->h[6]+=g;ctx->h[7]+=h;
}
static void sha_init(struct sha256 *ctx)
{
    static const u32 iv[8]={0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
    for (unsigned i=0;i<8;++i)ctx->h[i]=iv[i];
    ctx->bytes=0;ctx->used=0;
}
static void sha_update(struct sha256 *ctx, const u8 *data, usize n)
{
    ctx->bytes+=n;
    while (n--) {
        ctx->block[ctx->used++]=*data++;
        if (ctx->used==64) {sha_block(ctx);ctx->used=0;}
    }
}
static void sha_final(struct sha256 *ctx, char hex[65])
{
    static const char digits[]="0123456789abcdef";
    u64 bits=ctx->bytes*8;
    ctx->block[ctx->used++]=0x80;
    if (ctx->used>56) {
        while(ctx->used<64)ctx->block[ctx->used++]=0;
        sha_block(ctx);ctx->used=0;
    }
    while(ctx->used<56)ctx->block[ctx->used++]=0;
    for(unsigned i=0;i<8;++i)ctx->block[63-i]=(u8)(bits>>(8*i));
    sha_block(ctx);
    for(unsigned i=0;i<8;++i)for(unsigned j=0;j<8;++j)hex[8*i+j]=digits[(ctx->h[i]>>(28-4*j))&15];
    hex[64]=0;
}
static int hash_self_test(void)
{
    static const char *messages[]={"","abc","abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq"};
    static const char *expected[]={
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1"};
    for(unsigned i=0;i<3;++i) {
        struct sha256 ctx;char actual[65];sha_init(&ctx);
        /* Byte-at-a-time input exercises the streaming boundary independently. */
        for(usize j=0;j<length(messages[i]);++j)sha_update(&ctx,(const u8 *)messages[i]+j,1);
        sha_final(&ctx,actual);
        if(!equal(actual,expected[i]))return 0;
    }
    struct sha256 ctx;char actual[65];u8 block[1000];memset(block,'a',sizeof(block));sha_init(&ctx);
    for(unsigned i=0;i<1000;++i)sha_update(&ctx,block,sizeof(block));
    sha_final(&ctx,actual);
    return equal(actual,"cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0");
}

static long open_read(const char *p) { return S4(56,-100,p,0x80000|0x20000,0); }
static long read_file(const char *path, char *out, usize capacity)
{
    long fd=open_read(path);usize used=0;
    if(fd<0)return fd;
    for(;;) {
        if(used==capacity-1){S1(57,fd);return -7;}
        long n=S3(63,fd,out+used,capacity-1-used);
        if(n==-4)continue;
        if(n<0){S1(57,fd);return n;}
        if(!n)break;
        used+=(usize)n;
    }
    S1(57,fd);out[used]=0;return (long)used;
}
static int verify_payload(const struct payload_row *row)
{
    long fd=open_read(row->path);
    if(fd<0)return 0;
    struct sha256 ctx;char hex[65];u8 buffer[32768];u64 bytes=0;
    sha_init(&ctx);
    for(;;) {
        long n=S3(63,fd,buffer,sizeof(buffer));
        if(n==-4)continue;
        if(n<0){S1(57,fd);return 0;}
        if(!n)break;
        bytes+=(u64)n;
        if(bytes>row->bytes){S1(57,fd);return 0;}
        sha_update(&ctx,buffer,(usize)n);
    }
    S1(57,fd);sha_final(&ctx,hex);
    return bytes==row->bytes && equal(hex,row->sha256);
}
static int has_token(const char *text,const char *token)
{
    usize n=length(token),seen=0;
    while(*text) {
        while(*text==' '||*text=='\n'||*text=='\t')++text;
        const char *start=text;
        while(*text&&*text!=' '&&*text!='\n'&&*text!='\t')++text;
        if((usize)(text-start)==n&&bytes_equal(start,token,n))++seen;
    }
    return seen==1;
}
static int compatible(const char *raw,usize size,const char *wanted)
{
    usize at=0,n=length(wanted);
    while(at<size) {
        usize end=at;
        while(end<size&&raw[end])++end;
        if(end==size)return 0;
        if(end-at==n&&bytes_equal(raw+at,wanted,n))return 1;
        at=end+1;
    }
    return 0;
}
static long kmsg=-1;
static void own_kmsg(long fd)
{
    kmsg=-1;
    if(fd<0)return;
    if(fd<=2) {
        long owned;
        /* AArch64 fcntl=25, F_DUPFD_CLOEXEC=1024+6; reserve above stdio. */
        do {owned=S3(25,fd,1030,3);} while(owned==-4);
        /* close is not retried: an interrupted close may have released fd. */
        S1(57,fd);
        if(owned<3)return;
        fd=owned;
    }
    kmsg=fd;
}
static void write_all(long fd,const char *value,usize n)
{
    while(n) {
        long got=S3(64,fd,value,n);
        if(got==-4)continue;
        if(got<=0)return;
        value+=got;n-=(usize)got;
    }
}
static char *append(char *out,const char *value)
{
    while(*value)*out++=*value++;
    return out;
}
static char *decimal(char *out,long value)
{
    char digits[24];usize n=0;
    if(value<0){*out++='-';value=-value;}
    do{digits[n++]=(char)('0'+value%10);value/=10;}while(value);
    while(n)*out++=digits[--n];
    return out;
}
static void event(const char *phase,int passed,long value)
{
    char line[256];char *out=append(line,"<6>");const char *body=out;
    out=append(out,"TB371FC_FRESH_MINIMAL_V1 {\"phase\":\"");out=append(out,phase);
    out=append(out,"\",\"passed\":");out=append(out,passed?"true":"false");
    out=append(out,",\"value\":");out=decimal(out,value);out=append(out,"}\n");
    write_all(1,body,(usize)(out-body));
    if(kmsg>=0) {
        long written;
        /* One write is one kmsg record. Retry only EINTR, with the whole record.
         * A short/zero/error result is never continued as a second record.
         * Even a full return can mean rate-limit loss; only the host ledger
         * establishes that all nine markers actually reached the serial log. */
        do {written=S3(64,kmsg,line,(usize)(out-line));} while(written==-4);
    }
}
static void sleep_ms(long ms)
{
    long ts[2]={ms/1000,(ms%1000)*1000000};
    S2(101,ts,0);
}
static __attribute__((noreturn)) void stop(const char *phase,long value)
{
    event(phase,0,value);
    for(;;)sleep_ms(1000);
}
static int mount_one(const char *type,const char *where,long flags)
{
    long rc=S5(40,type,where,type,flags,0);
    return rc==0||rc==-16;
}
static long load_module(const char *path)
{
    long fd=open_read(path);
    if(fd<0)return fd;
    long rc=S3(273,fd,"",0);
    S1(57,fd);
    return rc;
}
static void reopen_console(void)
{
    long fd=S4(56,-100,"/dev/console",2|0x800|0x80000,0);
    if(fd>=0){S3(24,fd,1,0);S3(24,fd,2,0);if(fd>2)S1(57,fd);}
}
int init_main(long argc,char **argv)
{
    if(argc==2&&equal(argv[1],"--self-test")) {
        int okay=hash_self_test();event("sha256-self-test",okay,4);return okay?0:90;
    }
    if(!hash_self_test())stop("sha256-self-test",0);
    if(S0(172)!=1)stop("requires-pid1",S0(172));
    if(!mount_one("devtmpfs","/dev",2)||!mount_one("proc","/proc",14)||
       !mount_one("sysfs","/sys",14))stop("mounts",0);
    own_kmsg(S4(56,-100,"/dev/kmsg",1|0x800|0x80000,0));
    event("pid1",1,1);
    char uts[6][65];
    if(S1(160,uts)!=0||!equal(uts[2],EXPECTED_RELEASE)||!equal(uts[4],"aarch64"))
        stop("kernel-identity",0);
    event("kernel-identity",1,1);
    char cmdline[4096],compat[1024],enforce[16];
    long csize=read_file("/proc/device-tree/compatible",compat,sizeof(compat));
    if(read_file("/proc/cmdline",cmdline,sizeof(cmdline))<0||csize<0)
        stop("machine-inputs",0);
    int native=compatible(compat,(usize)csize,"lenovo,tb371fc");
    int virt=compatible(compat,(usize)csize,"linux,dummy-virt");
    if(native==virt||(!native&&!virt))stop("machine-compatible",0);
    if(!has_token(cmdline,native?"rd.tb371fc.fresh-minimal=tb371fc":"rd.tb371fc.fresh-minimal=virt"))
        stop("machine-opt-in",0);
    event(native?"machine-tb371fc":"machine-virt",1,1);
    if(!has_token(cmdline,"module.sig_enforce=1")||
       read_file("/sys/module/module/parameters/sig_enforce",enforce,sizeof(enforce))<0||
       (!equal(enforce,"Y\n")&&!equal(enforce,"1\n")))stop("signature-enforcement",0);
    event("signature-enforcement",1,1);
    if(MODULE_COUNT!=84)stop("module-count",MODULE_COUNT);
    for(unsigned i=0;i<MODULE_COUNT;++i)
        if(!verify_payload(&modules[i]))stop("module-sha256",(long)i);
    if(!verify_payload(&unsigned_autofs))stop("negative-payload-sha256",0);
    event("module-sha256",1,MODULE_COUNT);
    if(native) {
        for(unsigned i=0;i<SUPPLIER_COUNT;++i) {
            long rc=load_module(supplier_paths[i]);
            if(rc!=0)stop("early-supplier-load",rc);
        }
        sleep_ms(1000);reopen_console();
        event("early-suppliers",1,SUPPLIER_COUNT);
    } else event("early-suppliers-skipped-virt",1,0);
    long rc=load_module(unsigned_autofs.path);
    if(rc!=-129)stop("unsigned-module-rejection",rc); /* Linux 6.12 enforce path returns EKEYREJECTED. */
    event("unsigned-module-rejection",1,rc);
    rc=load_module(AUTOFS_SIGNED_PATH);
    if(rc!=0)stop("signed-module-load",rc);
    char state[32];
    if(read_file("/sys/module/autofs4/initstate",state,sizeof(state))<0||!equal(state,"live\n"))
        stop("signed-module-live",0);
    event("signed-module-live",1,1);
    event(native?"passed-tb371fc":"passed-virt",1,MODULE_COUNT);
    /* The external owned QEMU runner ends this VM after validating the marker. */
    for(;;)sleep_ms(1000);
}
__asm__(".global _start\n"
        ".type _start,%function\n"
        "_start:\n"
        "mov x29,xzr\n"
        "mov x30,xzr\n"
        "ldr x0,[sp]\n"
        "add x1,sp,#8\n"
        "bl init_main\n"
        "mov x8,#93\n"
        "svc #0\n");
