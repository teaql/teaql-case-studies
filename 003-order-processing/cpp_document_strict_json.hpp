#pragma once

// This application accepts a deliberately small JSON command, not arbitrary JSON.
// Json::parse validates syntax/UTF-8 but folds duplicate map keys. Validate first,
// then walk that valid input and compare decoded object keys before accepting it.
class CommandJsonBoundary {
    Memory memory_;
    std::string_view input_;
    std::size_t position_ = 0;
    std::size_t nodes_ = 0;

    void space() {
        while (position_ < input_.size() &&
               (input_[position_] == ' ' || input_[position_] == '\n' ||
                input_[position_] == '\r' || input_[position_] == '\t')) {
            ++position_;
        }
    }

    std::string_view string() {
        const auto start = position_;
        validate(input_[position_++] == '"');
        while (position_ < input_.size()) {
            const char c = input_[position_++];
            if (c == '"') {
                return input_.substr(start, position_ - start);
            }
            if (c == '\\') {
                validate(position_ < input_.size());
                ++position_;
            }
        }
        throw DocumentRoundTripError::validation_failed();
    }

    void value(unsigned depth) {
        validate(depth <= 32 && ++nodes_ <= 4096);
        space();
        validate(position_ < input_.size());
        const char c = input_[position_];
        if (c == '"') {
            string();
            return;
        }
        if (c == '{' || c == '[') {
            const char close = c == '{' ? '}' : ']';
            ++position_;
            space();
            std::set<std::string> keys;
            if (input_[position_] == close) {
                ++position_;
                return;
            }
            while (true) {
                if (c == '{') {
                    space();
                    const auto encoded = string();
                    auto decoded = Json::parse(memory_, encoded);
                    validate(bool(decoded));
                    validate(keys.insert(std::string(text(*decoded))).second);
                    space();
                    validate(input_[position_++] == ':');
                }
                value(depth + 1);
                space();
                validate(position_ < input_.size());
                if (input_[position_] == close) {
                    ++position_;
                    break;
                }
                validate(input_[position_++] == ',');
                space();
            }
            return;
        }
        while (position_ < input_.size() && input_[position_] != ',' && input_[position_] != '}' &&
               input_[position_] != ']' && input_[position_] != ' ' && input_[position_] != '\n' &&
               input_[position_] != '\r' && input_[position_] != '\t') {
            ++position_;
        }
    }

public:
    CommandJsonBoundary(Memory memory, std::string_view input) : memory_(memory), input_(input) {}

    void check() {
        validate(input_.size() <= 256000);
        value(0);
        space();
        validate(position_ == input_.size());
    }
};
