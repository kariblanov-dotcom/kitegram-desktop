#!/usr/bin/env python3
"""Show a Gram wallet card in the KiteGrams desktop self-profile.

The layer232 wallet patch already exposes walletProfileBalance on UserData and
renders "💎 N GRAM" in the profile status label. This adds the visual card
itself: a gradient bank-style card with the current GRAM balance that opens
the wallet panel when clicked. No Q_OBJECT/moc or new CMake sources needed.
"""
from pathlib import Path
import sys

MARKER = "KiteGrams: profile Gram card"


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected 1 anchor, found {count}")
    return source.replace(old, new, 1)


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch_profile_gram_card.py <source root>")
    path = Path(sys.argv[1]) / "Telegram/SourceFiles/info/profile/info_profile_actions.cpp"
    text = path.read_text(encoding="utf-8")
    if MARKER in text:
        print("profile Gram card patch already applied")
        return

    text = replace_once(
        text,
        '#include "window/window_controller.h" // Window::Controller::show.\n',
        '#include "wallet/wallet_panel.h"\n'
        '#include "window/window_controller.h" // Window::Controller::show.\n',
        "wallet_panel include",
    )
    text = replace_once(
        text,
        "#include <QtGui/QGuiApplication>\n#include <QtGui/QClipboard>\n",
        "#include <QtGui/QGuiApplication>\n"
        "#include <QtGui/QClipboard>\n"
        "#include <QtGui/QLinearGradient>\n"
        "#include <QtGui/QMouseEvent>\n"
        "#include <QtGui/QPainterPath>\n",
        "Qt includes",
    )
    text = replace_once(
        text,
        "constexpr auto kPeerIdLinkIndex = uint16(1);\n",
        "constexpr auto kPeerIdLinkIndex = uint16(1);\n"
        "constexpr auto kKiteGramCardHeight = 152;\n",
        "card height constant",
    )
    text = replace_once(
        text,
        "\t[[nodiscard]] Section makePersonalChannel(not_null<UserData*> user);\n",
        "\t// KiteGrams: profile Gram card.\n"
        "\t[[nodiscard]] Section makeGramCard(not_null<UserData*> user);\n"
        "\t[[nodiscard]] Section makePersonalChannel(not_null<UserData*> user);\n",
        "DetailsFiller method",
    )

    impl = r'''// KiteGrams: profile Gram card.
Section DetailsFiller::makeGramCard(not_null<UserData*> user) {
	const auto parent = _stack->layout();
	auto result = object_ptr<Ui::SlideWrap<Ui::VerticalLayout>>(
		parent,
		object_ptr<Ui::VerticalLayout>(parent));
	const auto container = result->entity();
	const auto card = container->add(
		object_ptr<Ui::FixedHeightWidget>(container, kKiteGramCardHeight));
	card->setCursor(Qt::PointingHandCursor);

	base::install_event_filter(card, [=](not_null<QEvent*> e) {
		if (e->type() == QEvent::MouseButtonRelease) {
			const auto mouse = static_cast<QMouseEvent*>(e.get());
			if (mouse->button() == Qt::LeftButton
				&& card->rect().contains(mouse->pos())) {
				Wallet::ShowWallet(&user->session());
			}
			return base::EventFilterResult::Cancel;
		}
		return base::EventFilterResult::Continue;
	}, card->lifetime());

	card->paintRequest() | rpl::on_next([=](QRect clip) {
		auto p = QPainter(card);
		auto hq = PainterHighQualityEnabler(p);
		p.setClipRect(clip);
		const auto rect = card->rect();

		QPainterPath shape;
		shape.addRoundedRect(rect, 18, 18);
		QLinearGradient gradient(rect.topLeft(), rect.bottomRight());
		gradient.setColorAt(0.f, QColor(23, 37, 84));
		gradient.setColorAt(0.55f, QColor(73, 57, 152));
		gradient.setColorAt(1.f, QColor(36, 128, 191));
		p.fillPath(shape, gradient);

		p.setPen(Qt::NoPen);
		p.setBrush(QColor(255, 255, 255, 22));
		p.drawEllipse(rect.right() - 96, -46, 160, 160);
		p.setBrush(QColor(255, 255, 255, 14));
		p.drawEllipse(rect.right() - 32, 62, 96, 96);

		const auto left = 22;
		const auto contentWidth = std::max(rect.width() - 2 * left, 1);

		auto small = p.font();
		small.setPixelSize(12);
		small.setBold(true);
		p.setFont(small);
		p.setPen(QColor(255, 255, 255, 205));
		p.drawText(
			QRect(left, 18, contentWidth, 20),
			u"GRAM WALLET"_q,
			Qt::AlignLeft | Qt::AlignVCenter);

		auto amount = QString();
		if (const auto balance = user->walletProfileBalance;
			balance && *balance >= 0) {
			const auto whole = *balance / 1000000000;
			const auto rest = *balance % 1000000000;
			amount = QString::number(whole);
			if (rest) {
				auto decimals = QString::number(rest).rightJustified(9, QChar('0'));
				while (decimals.endsWith(QChar('0'))) decimals.chop(1);
				amount += u"."_q + decimals;
			}
		} else {
			amount = u"\u2026"_q;
		}

		auto big = p.font();
		big.setPixelSize(30);
		big.setBold(true);
		p.setFont(big);
		p.setPen(QColor(255, 255, 255));
		p.drawText(
			QRect(left, 46, contentWidth, 44),
			amount + u" GRAM"_q,
			Qt::AlignLeft | Qt::AlignVCenter);

		p.setFont(small);
		p.setPen(QColor(255, 255, 255, 185));
		p.drawText(
			QRect(left, 110, contentWidth, 22),
			u"\u041e\u0442\u043a\u0440\u044b\u0442\u044c \u043a\u043e\u0448\u0435\u043b\u0451\u043a  \u203a"_q,
			Qt::AlignLeft | Qt::AlignVCenter);
	}, card->lifetime());

	user->session().changes().peerFlagsValue(
		user,
		Data::PeerUpdate::Flag::FullInfo
	) | rpl::on_next([=] {
		card->update();
	}, card->lifetime());

	result->toggleOn(rpl::single(true));
	result->finishAnimating();
	return Section{ .widget = std::move(result) };
}

'''
    text = replace_once(
        text,
        "Section DetailsFiller::makePersonalChannel(not_null<UserData*> user) {",
        impl + "Section DetailsFiller::makePersonalChannel(not_null<UserData*> user) {",
        "makePersonalChannel impl",
    )
    text = replace_once(
        text,
        "	if (const auto user = _sublist ? nullptr : _peer->asUser()) {\n"
        "		_stack->add(makePersonalChannel(user));\n",
        "	if (const auto user = _sublist ? nullptr : _peer->asUser()) {\n"
        "		if (user->isSelf()) {\n"
        "			_stack->add(makeGramCard(user));\n"
        "			_stack->addPlainSeparator();\n"
        "		}\n"
        "		_stack->add(makePersonalChannel(user));\n",
        "buildSections self profile",
    )

    path.write_text(text, encoding="utf-8", newline="\n")
    print("patched profile Gram card into", path)


if __name__ == "__main__":
    main()
