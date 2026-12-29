#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Add KiteGrams's falling snowflakes to the tdesktop main window.

The snow is a mouse-transparent QWidget above every other child of the
window body: chats, the login screen, settings layers and the media preview.
Flakes are drawn with QPainter (six-armed paths, no image assets, no extra
CMake sources) and animated at 25 fps with small per-flake dirty rectangles,
so only the pixels under the snow are repainted.

Idempotent: markers are checked before every edit and every anchor must
occur exactly once. A missing anchor is a hard failure - shipping a build
without the snow is worse than stopping the pipeline.
"""

import pathlib
import sys

MARKER = "KiteSnowfall"

INCLUDES_OLD = "#include <QtGui/QWindow>\n"
INCLUDES_NEW = """#include <QtGui/QWindow>

// KiteGrams: falling snowflakes (header-only, no extra CMake sources).
#include "core/kite_snow_settings.h"
#include <QtCore/QElapsedTimer>
#include <QtCore/QRect>
#include <QtCore/QTimer>
#include <QtGui/QColor>
#include <QtGui/QGuiApplication>
#include <QtGui/QPaintEvent>
#include <QtGui/QPainter>
#include <QtGui/QPainterPath>
#include <QtGui/QPen>
#include <QtGui/QRegion>
#include <QtGui/QResizeEvent>
#include <QtGui/QScreen>
#include <cmath>
#include <random>
#include <vector>
"""

SNOW_CLASS = r'''// KiteGrams: a gentle snowfall over the entire screen while KiteGrams runs.
// The overlay is a frameless, click-through, always-on-top transparent window
// spanning all connected monitors; it needs no Q_OBJECT/moc or CMake sources.
namespace {

constexpr auto kKiteSnowFrameMs = 83;

QRect KiteVirtualDesktop() {
	auto rect = QRect();
	const auto screens = QGuiApplication::screens();
	for (const auto *screen : screens) {
		if (screen) {
			rect = rect.united(screen->geometry());
		}
	}
	if (rect.isEmpty()) {
		rect = QRect(0, 0, 1920, 1080);
	}
	return rect;
}

QPainterPath KiteSnowflakePath() {
	auto path = QPainterPath();
	for (int i = 0; i < 6; ++i) {
		const auto angle = i * (M_PI / 3.);
		const auto ax = std::sin(angle);
		const auto ay = -std::cos(angle);
		const auto px = -ay;
		const auto py = ax;
		path.moveTo(0, 0);
		path.lineTo(ax, ay);
		for (const auto t : { 0.48, 0.72 }) {
			path.moveTo(ax * t, ay * t);
			path.lineTo(ax * t + px * 0.2, ay * t + py * 0.2);
			path.moveTo(ax * t, ay * t);
			path.lineTo(ax * t - px * 0.2, ay * t - py * 0.2);
		}
	}
	return path;
}

class KiteSnowfall final : public QWidget {
public:
	explicit KiteSnowfall(QWidget *parent)
	: QWidget(parent, Qt::Window | Qt::FramelessWindowHint
		| Qt::WindowStaysOnTopHint | Qt::Tool)
	, _path(KiteSnowflakePath()) {
		setAttribute(Qt::WA_TranslucentBackground, true);
		setAttribute(Qt::WA_NoSystemBackground, true);
		setAttribute(Qt::WA_TransparentForMouseEvents, true);
		setFocusPolicy(Qt::NoFocus);
		setGeometry(KiteVirtualDesktop());
		_clock.start();
		_timer = new QTimer(this);
		_timer->setInterval(kKiteSnowFrameMs);
		QObject::connect(_timer, &QTimer::timeout, this, [this] { tick(); });
		QObject::connect(qApp, &QGuiApplication::applicationStateChanged, this, [this](Qt::ApplicationState state) {
			_appActive = (state == Qt::ApplicationActive);
			if (!_appActive) _clock.restart();
		});
		_appActive = (QGuiApplication::applicationState() == Qt::ApplicationActive);
		_timer->start();
	}

protected:
	void tick() {
		const auto &settings = KiteSnowSettings::Current();
		const auto parent = parentWidget();
		const auto windowVisible = parent && !parent->isHidden() && !parent->isMinimized();
		const auto shouldShow = settings.enabled && windowVisible;
		if (isHidden() == shouldShow) {
			setVisible(shouldShow);
			_clock.restart();
		}
		if (!shouldShow) {
			_clock.restart();
			return;
		}
		if (!_appActive) {
			_clock.restart();
			return;
		}
		const auto desktop = KiteVirtualDesktop();
		if (desktop != geometry()) {
			setGeometry(desktop);
			KiteResetFlakes();
			update();
		}
		if (_dense != settings.dense) {
			KiteResetFlakes();
		}
		const auto dt = std::min(_clock.restart() / 1000., 0.15)
			* (settings.slow ? 0.55 : 1.);
		_elapsed += dt;
		auto dirty = QRegion();
		for (auto &flake : _flakes) {
			dirty += KiteFlakeRect(flake);
			flake.y += flake.speed * dt;
			flake.x += (flake.drift
				+ std::sin(_elapsed * 0.7 + flake.phase) * 12.) * dt;
			flake.angle += flake.spin * dt;
			if (flake.y - flake.size > height()) {
				flake.y = -flake.size;
			}
			if (flake.x < -flake.size) {
				flake.x = width() + flake.size;
			} else if (flake.x > width() + flake.size) {
				flake.x = -flake.size;
			}
			dirty += KiteFlakeRect(flake);
		}
		update(dirty);
	}

	void resizeEvent(QResizeEvent *e) override {
		QWidget::resizeEvent(e);
		KiteResetFlakes();
		update();
	}

	void paintEvent(QPaintEvent *e) override {
		auto p = QPainter(this);
		p.setClipRegion(e->region());
		p.setRenderHint(QPainter::Antialiasing, true);
		for (const auto &flake : _flakes) {
			if (!e->region().intersects(KiteFlakeRect(flake))) {
				continue;
			}
			p.save();
			p.translate(flake.x, flake.y);
			p.rotate(flake.angle);
			p.scale(flake.size, flake.size);
			auto pen = QPen(QColor(255, 255, 255, int(flake.alpha * 235)));
			pen.setWidthF(0.16);
			pen.setCapStyle(Qt::RoundCap);
			p.setPen(pen);
			p.drawPath(_path);
			p.restore();
		}
	}

private:
	struct Flake {
		double x = 0.;
		double y = 0.;
		double size = 8.;
		double speed = 30.;
		double drift = 0.;
		double phase = 0.;
		double angle = 0.;
		double spin = 0.;
		double alpha = .5;
	};

	static QRect KiteFlakeRect(const Flake &flake) {
		const auto radius = int(flake.size * 1.35) + 2;
		return QRect(int(flake.x) - radius, int(flake.y) - radius,
			radius * 2, radius * 2);
	}

	void KiteResetFlakes() {
		_flakes.clear();
		_dense = KiteSnowSettings::Current().dense;
        const auto count = qBound(4, (width() * height()) / (_dense ? 60000 : 120000), 22);
		auto random = std::mt19937(0x5845524Fu); // XERO
		auto uniform = std::uniform_real_distribution<double>(0., 1.);
		_flakes.reserve(count);
		for (int i = 0; i < count; ++i) {
			auto flake = Flake();
			flake.size = 6. + uniform(random) * 14.;
			flake.speed = 16. + uniform(random) * 34.;
			flake.drift = -5. + uniform(random) * 10.;
			flake.phase = uniform(random) * 2. * M_PI;
			flake.angle = uniform(random) * 360.;
			flake.spin = -22. + uniform(random) * 44.;
			flake.alpha = .28 + uniform(random) * .42;
			flake.x = uniform(random) * width();
			flake.y = uniform(random) * height();
			_flakes.push_back(flake);
		}
	}

	bool _dense = false;
	std::vector<Flake> _flakes;
	QPainterPath _path;
	QElapsedTimer _clock;
	QTimer *_timer = nullptr;
	bool _appActive = true;
	double _elapsed = 0.;
};

} // namespace

'''

CLASS_ANCHOR = "} // namespace\n\nconst char kOptionAutoScrollInactiveChat[]"

CTOR_OLD = "\tsetAttribute(Qt::WA_OpaquePaintEvent);\n}\n\nvoid MainWindow::initHook()"
CTOR_NEW = """\tsetAttribute(Qt::WA_OpaquePaintEvent);

\t// KiteGrams: snowflakes cover the whole screen while the app is visible.
\t_snowfall = new KiteSnowfall(this);
\t_snowfall->setGeometry(KiteVirtualDesktop());
\t_snowfall->setVisible(KiteSnowSettings::Current().enabled);
\traiseSnowfall();
}

void MainWindow::initHook()"""

FIX_ORDER_DEF_OLD = "void MainWindow::fixOrder() {\n"
FIX_ORDER_DEF_NEW = """void MainWindow::raiseSnowfall() {
\tif (_snowfall) {
\t\t_snowfall->raise();
\t}
}

void MainWindow::fixOrder() {
"""

FIX_ORDER_OLD = """void MainWindow::fixOrder() {
\tif (_setupEmailLock) _setupEmailLock->raise();
\tif (_passcodeLock) _passcodeLock->raise();
\tif (_layer) _layer->raise();
\traiseMediaPreview();
}
"""
FIX_ORDER_NEW = """void MainWindow::fixOrder() {
\tif (_setupEmailLock) _setupEmailLock->raise();
\tif (_passcodeLock) _passcodeLock->raise();
\tif (_layer) _layer->raise();
\traiseMediaPreview();
\traiseSnowfall();
}
"""

MEDIA_OLD = """void MainWindow::raiseMediaPreview() {
\tif (_mediaPreview) _mediaPreview->raise();
\tif (_testingThemeWarning) _testingThemeWarning->raise();
}
"""
MEDIA_NEW = """void MainWindow::raiseMediaPreview() {
\tif (_mediaPreview) _mediaPreview->raise();
\tif (_testingThemeWarning) _testingThemeWarning->raise();
\traiseSnowfall();
}
"""

LAYER_OLD = """\tif (const auto controller = sessionController()) {
\t\tcontroller->enableGifPauseReason(Window::GifPauseReason::Layer);
\t}
}

void MainWindow::destroyLayer()"""
LAYER_NEW = """\tif (const auto controller = sessionController()) {
\t\tcontroller->enableGifPauseReason(Window::GifPauseReason::Layer);
\t}
\traiseSnowfall();
}

void MainWindow::destroyLayer()"""

WARNING_OLD = """\t\t\t_testingThemeWarning->setHiddenCallback([this] { _testingThemeWarning.destroyDelayed(); });
\t\t}
"""
WARNING_NEW = """\t\t\t_testingThemeWarning->setHiddenCallback([this] { _testingThemeWarning.destroyDelayed(); });
\t\t\traiseSnowfall();
\t\t}
"""

GEOMETRY_OLD = """\tif (_testingThemeWarning) _testingThemeWarning->setGeometry(body);

\tif (_main) _main->checkMainSectionToLayer();
"""
GEOMETRY_NEW = """\tif (_testingThemeWarning) _testingThemeWarning->setGeometry(body);

\tif (_snowfall) {
\t\t_snowfall->setGeometry(KiteVirtualDesktop());
\t\traiseSnowfall();
\t}
\tif (_main) _main->checkMainSectionToLayer();
"""

HEADER_METHOD_OLD = "\tvoid raiseMediaPreview();\n"
HEADER_METHOD_NEW = "\tvoid raiseMediaPreview();\n\tvoid raiseSnowfall();\n"

HEADER_MEMBER_OLD = "\tQPoint _lastMousePosition;\n"
HEADER_MEMBER_NEW = "\tQPoint _lastMousePosition;\n\n\t// KiteGrams: full-screen falling snowflakes overlay.\n\tQWidget *_snowfall = nullptr;\n"

CPP_PATCHES = [
    ("includes", INCLUDES_OLD, INCLUDES_NEW),
    ("snowfall class", CLASS_ANCHOR, SNOW_CLASS + CLASS_ANCHOR),
    ("constructor", CTOR_OLD, CTOR_NEW),
    ("raiseSnowfall definition", FIX_ORDER_DEF_OLD, FIX_ORDER_DEF_NEW),
    ("fixOrder", FIX_ORDER_OLD, FIX_ORDER_NEW),
    ("raiseMediaPreview", MEDIA_OLD, MEDIA_NEW),
    ("layer creation", LAYER_OLD, LAYER_NEW),
    ("theme warning", WARNING_OLD, WARNING_NEW),
    ("geometry", GEOMETRY_OLD, GEOMETRY_NEW),
]

HEADER_PATCHES = [
    ("method", HEADER_METHOD_OLD, HEADER_METHOD_NEW),
    ("member", HEADER_MEMBER_OLD, HEADER_MEMBER_NEW),
]


def read(path):
    with open(path, encoding="utf-8", newline="") as handle:
        # Base files arrive with CRLF from git on Windows; anchors use LF.
        return handle.read().replace("\r\n", "\n")


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def apply(path, patches, marker):
    text = read(path)
    if marker in text:
        print("  = %s: snowfall already present" % path.name)
        return True
    problems = []
    for label, old, new in patches:
        count = text.count(old)
        if count != 1:
            problems.append("%s: anchor '%s' found %d times" % (path.name, label, count))
            continue
        text = text.replace(old, new, 1)
    if problems:
        for problem in problems:
            print("  FAIL " + problem, file=sys.stderr)
        return False
    write(path, text)
    print("  + %s: snowfall installed" % path.name)
    return True


def main():
    if len(sys.argv) != 2:
        print("usage: patch_snowfall.py <tdesktop-source-root>", file=sys.stderr)
        return 2
    root = pathlib.Path(sys.argv[1])
    header = root / "Telegram/SourceFiles/mainwindow.h"
    source = root / "Telegram/SourceFiles/mainwindow.cpp"
    for path in (header, source):
        if not path.is_file():
            print("FAIL: no file %s" % path, file=sys.stderr)
            return 1
    ok = apply(header, HEADER_PATCHES, "raiseSnowfall")
    ok = apply(source, CPP_PATCHES, MARKER) and ok
    if not ok:
        return 1
    checks = {
        header: ["raiseSnowfall", "QWidget *_snowfall"],
        source: ["KiteSnowfall", "raiseSnowfall", "KiteVirtualDesktop", "new KiteSnowfall(this)"],
    }
    for path, markers in checks.items():
        text = read(path)
        for marker in markers:
            if marker not in text:
                print("FAIL: %s missing '%s'" % (path.name, marker), file=sys.stderr)
                return 1
    print("KiteGrams snowfall ready.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
