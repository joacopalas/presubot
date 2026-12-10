FROM rust:1.82-bookworm AS builder

WORKDIR /build

# Primero solo manifiestos + main.rs vacío para cachear deps
COPY Cargo.toml Cargo.lock ./
RUN mkdir -p src && echo 'fn main() {}' > src/main.rs
RUN cargo build --release
RUN rm -rf src

# Ahora copiamos el código real y reconstruimos
COPY src ./src
RUN touch src/main.rs  # invalidar caché del dummy
RUN cargo build --release

FROM debian:bookworm-slim

RUN apt-get update && \
    apt-get install -y --no-install-recommends ca-certificates && \
    rm -rf /var/lib/apt/lists/*

COPY --from=builder /build/target/release/presubot-backend /usr/local/bin/presubot-backend

EXPOSE 3001

CMD ["presubot-backend"]