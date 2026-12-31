// Tiny CCTV screensaver: a WKWebView showing the bundled pixel-art page, fed with
// status polled from the local helper (helper/tinycctv.py) on 127.0.0.1:47600.
#import <ScreenSaver/ScreenSaver.h>
#import <WebKit/WebKit.h>
#import <QuartzCore/QuartzCore.h>
#import <objc/message.h>

static NSString *const kStatusURL = @"http://127.0.0.1:47600/status.json";

@interface TinyCCTVView : ScreenSaverView <WKNavigationDelegate>
@end

@implementation TinyCCTVView {
    WKWebView *_web;
    NSTimer *_timer;
    NSURLSession *_session;
    BOOL _loaded;
    BOOL _requested;     // page load started
    BOOL _mine;          // this copy plays the office
    NSDate *_born;       // first time the display was not known
    NSView *_still;      // static office picture for the small preview in System Settings
}

- (instancetype)initWithFrame:(NSRect)frame isPreview:(BOOL)isPreview {
    self = [super initWithFrame:frame isPreview:isPreview];
    if (!self) return nil;
    self.animationTimeInterval = 1.0;

    NSURLSessionConfiguration *cfg = [NSURLSessionConfiguration ephemeralSessionConfiguration];
    cfg.timeoutIntervalForRequest = 1.5;
    _session = [NSURLSession sessionWithConfiguration:cfg];

    _web = [[WKWebView alloc] initWithFrame:self.bounds configuration:[WKWebViewConfiguration new]];
    _web.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
    _web.navigationDelegate = self;
    // With two displays macOS reports one saver window as occluded and never corrects it, so WebKit
    // stops painting that view and the display goes black. Tell WebKit not to go by window occlusion.
    SEL noOcclusion = NSSelectorFromString(@"_setWindowOcclusionDetectionEnabled:");
    if ([_web respondsToSelector:noOcclusion]) ((void (*)(id, SEL, BOOL))objc_msgSend)(_web, noOcclusion, NO);
    [_web setValue:@NO forKey:@"drawsBackground"];
    [self addSubview:_web];

    if (isPreview) {
        NSImage *img = [[NSImage alloc] initWithContentsOfURL:[[NSBundle bundleForClass:[self class]] URLForResource:@"thumbnail@2x" withExtension:@"png"]];
        if (img) {
            _still = [[NSView alloc] initWithFrame:self.bounds];
            _still.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
            _still.wantsLayer = YES;
            _still.layer.contents = img;
            _still.layer.contentsGravity = kCAGravityResizeAspectFill;
                        _still.layer.masksToBounds = YES;
            [self addSubview:_still];
            [self updateStill];
        }
    }

    [self decide];

    // macOS 14+ keeps legacyScreenSaver alive after the saver is dismissed; quit so we stop polling.
    [[NSDistributedNotificationCenter defaultCenter] addObserver:self
                                                        selector:@selector(saverWillStop:)
                                                            name:@"com.apple.screensaver.willstop"
                                                          object:nil];
    return self;
}

// macOS 14+ can report isPreview for the real saver too, so go by size: only a small view is the Settings preview.
- (void)updateStill {
    _still.hidden = self.bounds.size.width > 480;
}

- (void)setFrameSize:(NSSize)size {
    [super setFrameSize:size];
    [self updateStill];
    [self decide];
}

- (void)viewDidMoveToWindow {
    [super viewDidMoveToWindow];
    [self decide];
}

// macOS runs one copy of the saver on each display, all in one process. The office plays on the
// primary display only (the one with the menu bar); the other displays stay black.
// Some copies never learn their display (window.screen stays nil). Such a copy waits a moment and
// plays only if no other copy has taken the primary display.
static BOOL gPrimaryTaken = NO;

- (BOOL)onOtherDisplay {
    if (self.bounds.size.width <= 480) return NO;            // Settings preview
    if (_mine) return NO;
    NSNumber *num = self.window.screen.deviceDescription[@"NSScreenNumber"];
    if (num) {
        if (num.unsignedIntValue != CGMainDisplayID()) return YES;
        gPrimaryTaken = _mine = YES;
        return NO;
    }
    if (gPrimaryTaken) return YES;
    if (!_born) _born = [NSDate date];
    if (-_born.timeIntervalSinceNow < 1.5) {
        __weak TinyCCTVView *weakSelf = self;
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(1.6 * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{ [weakSelf decide]; });
        return YES;
    }
    gPrimaryTaken = _mine = YES;
    return NO;
}

- (void)decide {
    BOOL off = [self onOtherDisplay];
    _web.hidden = off;
    if (off) {
        [_timer invalidate];
        _timer = nil;
        return;
    }
    if (!_requested) {
        _requested = YES;
        NSURL *page = [[NSBundle bundleForClass:[self class]] URLForResource:@"index" withExtension:@"html"];
        NSString *html = page ? [NSString stringWithContentsOfURL:page encoding:NSUTF8StringEncoding error:nil] : nil;
        [_web loadHTMLString:(html ?: @"<body style='background:#000;color:#fff'>index.html missing</body>") baseURL:nil];
    }
    if (self.isAnimating && !_timer) {
        _timer = [NSTimer timerWithTimeInterval:2.0 target:self selector:@selector(poll) userInfo:nil repeats:YES];
        [[NSRunLoop mainRunLoop] addTimer:_timer forMode:NSRunLoopCommonModes];
    }
}

- (void)dealloc {
    [[NSDistributedNotificationCenter defaultCenter] removeObserver:self];
    [_timer invalidate];
}

- (void)webView:(WKWebView *)webView didFinishNavigation:(WKNavigation *)navigation {
    _loaded = YES;
    [self poll];
}

- (void)startAnimation {
    [super startAnimation];
    [self decide];
}

- (void)stopAnimation {
    [super stopAnimation];
    [_timer invalidate];
    _timer = nil;
}

- (void)saverWillStop:(NSNotification *)note {
    if (self.isPreview) return;
    [_timer invalidate];
    _timer = nil;
    if (@available(macOS 14.0, *)) {
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(2 * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
            exit(0);
        });
    }
}

- (void)poll {
    if (!_loaded) return;
    NSURLRequest *req = [NSURLRequest requestWithURL:[NSURL URLWithString:kStatusURL]
                                         cachePolicy:NSURLRequestReloadIgnoringLocalCacheData
                                     timeoutInterval:1.5];
    __weak TinyCCTVView *weakSelf = self;
    [[_session dataTaskWithRequest:req completionHandler:^(NSData *data, NSURLResponse *resp, NSError *err) {
        NSString *js = @"window.setStatus && window.setStatus(null)";
        if (data && !err && [NSJSONSerialization JSONObjectWithData:data options:0 error:nil]) {
            NSString *json = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
            if (json) js = [NSString stringWithFormat:@"window.setStatus && window.setStatus(%@)", json];
        }
        dispatch_async(dispatch_get_main_queue(), ^{ [weakSelf push:js]; });
    }] resume];
}

- (void)push:(NSString *)js {
    [_web evaluateJavaScript:js completionHandler:nil];
}

- (void)drawRect:(NSRect)rect {
    [[NSColor blackColor] setFill];
    NSRectFill(rect);
}

- (BOOL)hasConfigureSheet { return NO; }
- (NSWindow *)configureSheet { return nil; }

@end
