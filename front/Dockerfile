FROM golang:1.26.12-alpine AS build
WORKDIR /src
COPY go.mod *.go ./
RUN CGO_ENABLED=0 go build -trimpath -o /vpc-front .

# Not scratch or distroless: Coolify asks /healthz with wget inside the container, and those have none.
FROM alpine:3.24
RUN adduser -D -H -u 10001 front
COPY --from=build /vpc-front /vpc-front
USER 10001
# The container gets 256 MB, and the kernel counts the buffers of its sockets in. Go stays below half of it, instead of being killed there.
ENV GOMEMLIMIT=120MiB
EXPOSE 8443
ENTRYPOINT ["/vpc-front"]
