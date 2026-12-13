// Standalone harness for netwerk/dns/DoQFraming.{h,cpp} of the DoQ draft.
// DoQFraming is dependency-free on purpose, so it can be compiled and run
// without a Firefox build. Build:
//   g++ -std=c++20 -Wall -Wextra -I <tree>/netwerk/dns
//       doq_framing_test.cpp <tree>/netwerk/dns/DoQFraming.cpp -o doq_framing_test
#include <cstdio>

#include "DoQFraming.h"

using namespace mozilla::net::doq;

int main() {
  int failures = 0;
  auto check = [&failures](bool aCondition, const char* aWhat) {
    if (!aCondition) {
      std::printf("FAIL %s\n", aWhat);
      ++failures;
    } else {
      std::printf("ok   %s\n", aWhat);
    }
  };

  const uint8_t message[] = {0x12, 0x34, 0x56};
  uint8_t out[8] = {};
  size_t written = 0;
  check(AppendMessage(out, sizeof(out), message, sizeof(message), &written),
        "append 3-byte message");
  check(written == 5, "written == 5");
  check(out[0] == 0 && out[1] == 3 && out[2] == 0x12 && out[4] == 0x56,
        "length prefix and payload");

  uint8_t exact[5] = {};
  check(AppendMessage(exact, sizeof(exact), message, sizeof(message), &written),
        "append into exact-size buffer");

  uint8_t small[4] = {};
  check(!AppendMessage(small, sizeof(small), message, sizeof(message), &written),
        "reject short buffer");

  check(!AppendMessage(out, sizeof(out), message, 0, &written),
        "reject empty message");

  const uint8_t partial[] = {0x00, 0x10, 0x01};
  const uint8_t* p = nullptr;
  size_t len = 0;
  size_t consumed = 0;
  check(ExtractMessage(partial, sizeof(partial), &p, &len, &consumed) ==
            ExtractResult::NeedMoreData,
        "partial message -> NeedMoreData");

  const uint8_t two[] = {0x00, 0x02, 0xaa, 0xbb, 0x00, 0x01, 0xcc};
  check(ExtractMessage(two, sizeof(two), &p, &len, &consumed) ==
            ExtractResult::Complete,
        "first of two messages complete");
  check(len == 2 && consumed == 4 && p[0] == 0xaa && p[1] == 0xbb,
        "first message values");
  check(ExtractMessage(two + consumed, sizeof(two) - consumed, &p, &len,
                       &consumed) == ExtractResult::Complete,
        "second message complete");
  check(len == 1 && consumed == 3 && p[0] == 0xcc, "second message values");

  const uint8_t zero[] = {0x00, 0x00};
  check(ExtractMessage(zero, sizeof(zero), &p, &len, &consumed) ==
                ExtractResult::Complete &&
            len == 0,
        "zero-length message extracts (rejected later by the DNS decoder)");

  std::printf("%d failure(s)\n", failures);
  return failures ? 1 : 0;
}
