/*
This file is part of Kitegram Desktop,
a Telegram Desktop fork for the Kitegram multi-server client.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "base/const_string.h"
#include "settings.h"

#include "rpl/event_stream.h"

#include <QtCore/QDir>
#include <QtCore/QFile>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>

// Kitegram: the snowfall toggle shared by the profile header and Settings.
// The value lives in tdata/kitegram_snow.json next to the other client data.
namespace KiteGram::Snow {

inline QString FilePath() {
	return cWorkingDir() + u"tdata/kitegram_snow.json"_q;
}

inline bool &Flag() {
	static bool value = false;
	return value;
}

inline bool &Loaded() {
	static bool value = false;
	return value;
}

inline rpl::event_stream<> &Stream() {
	static rpl::event_stream<> value;
	return value;
}

inline void load() {
	if (Loaded()) {
		return;
	}
	Loaded() = true;
	Flag() = true;
	QFile file(FilePath());
	if (file.open(QIODevice::ReadOnly)) {
		const auto document = QJsonDocument::fromJson(file.readAll());
		const auto object = document.object();
		if (object.contains(u"enabled"_q)) {
			Flag() = object.value(u"enabled"_q).toBool(true);
		}
	}
}

inline bool enabled() {
	load();
	return Flag();
}

inline void setEnabled(bool value) {
	load();
	if (Flag() == value) {
		return;
	}
	Flag() = value;
	QDir().mkpath(cWorkingDir() + u"tdata"_q);
	QFile file(FilePath());
	if (file.open(QIODevice::WriteOnly | QIODevice::Truncate)) {
		auto object = QJsonObject();
		object.insert(u"enabled"_q, value);
		file.write(QJsonDocument(object).toJson(QJsonDocument::Compact));
	}
	Stream().fire({});
}

inline rpl::producer<> changes() {
	return Stream().events();
}

} // namespace KiteGram::Snow
